# Шаги переобучения для Airflow (dags/retrain_pd_model.py). Каждый шаг можно запустить и руками:
#   python -m src.pipeline.retrain new-data --scenario concept   # имитация: пришли новые клиенты
#   python -m src.pipeline.retrain check      # дрейф или падение качества? код 99 = переобучать не нужно
#   python -m src.pipeline.retrain train      # обучение кандидата на train + новых данных
#   python -m src.pipeline.retrain validate   # автотесты кандидата, код 1 = кандидат не прошёл
#   python -m src.pipeline.retrain deploy     # регистрация в MLflow и canary
import argparse
import ast
import json
import os
import shutil
import subprocess
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split

from src.config import RANDOM_STATE, ROOT, TARGET, TEST_PATH, TRAIN_PATH
from src.models.metrics import best_threshold
from src.models.pipeline import create_pipeline
from src.monitoring import drift

INCOMING = ROOT / "data" / "incoming" / "new_clients.csv"
WORK = ROOT / "reports" / "retrain"
MODEL_PATH = ROOT / "models" / "model.pkl"
CANDIDATE_PATH = ROOT / "models" / "candidate.pkl"
SKIP = 99  # Код выхода, при котором Airflow помечает задачу как пропущенную

# Новые клиенты: часть test с одним из сценариев этапа 6
SCENARIOS = {
    "none": (0, lambda df: df),
    "drift": (2, drift.simulate_drift),
    "concept": (4, lambda df: drift.concept_drift(df, share=0.9)),
}
# Порог автотеста: на старых данных кандидат не хуже текущей модели больше чем на 0.01
MAX_OLD_DROP = 0.01
MIN_AUC = 0.70


def save(name, data):
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / f"{name}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(data, ensure_ascii=False, indent=2))


def load(name):
    return json.loads((WORK / f"{name}.json").read_text(encoding="utf-8"))


# Новые данные делятся пополам: на одной части учим кандидата, на другой проверяем
def split_incoming():
    new = pd.read_csv(INCOMING)
    fit, check = train_test_split(
        new, test_size=0.5, stratify=new[TARGET], random_state=RANDOM_STATE
    )
    return fit.drop(columns="row_id"), check.drop(columns="row_id"), new["row_id"]


def auc(model, df):
    return round(
        float(roc_auc_score(df[TARGET], model.predict_proba(df.drop(columns=[TARGET]))[:, 1])), 4
    )


def new_data(scenario):
    test = pd.read_csv(TEST_PATH)
    part, change = SCENARIOS[scenario]
    rows = np.array_split(test.sample(frac=1, random_state=42), 5)[part]
    batch = change(rows.reset_index(drop=True))
    batch.insert(0, "row_id", rows.index.to_numpy())
    INCOMING.parent.mkdir(parents=True, exist_ok=True)
    batch.to_csv(INCOMING, index=False)
    print(f"{INCOMING.relative_to(ROOT)}: {len(batch)} клиентов, сценарий {scenario}")


def check():
    # Запуск по расписанию без новых данных: проверять нечего
    if not INCOMING.exists():
        print("новых данных нет")
        sys.exit(SKIP)
    model = joblib.load(MODEL_PATH)
    base_auc = json.loads(drift.METRICS_PATH.read_text())["test_roc_auc"]
    new = pd.read_csv(INCOMING).drop(columns="row_id")
    reference = drift.prepare(pd.read_csv(TRAIN_PATH), model)
    current = drift.prepare(new, model)
    WORK.mkdir(parents=True, exist_ok=True)
    share, drifted = drift.data_drift(reference, current, WORK / "check_drift.html")
    new_auc = round(float(roc_auc_score(current[TARGET], current["pd"])), 4)
    retrain, reason = drift.decide(share, new_auc, base_auc)
    save(
        "check",
        {
            "клиентов": len(new),
            "дрейф": share,
            "уехали": drifted,
            "ROC-AUC на новых": new_auc,
            "ROC-AUC на test": base_auc,
            "переобучать": retrain,
            "причина": reason,
        },
    )
    if not retrain:
        sys.exit(SKIP)


def train():
    import mlflow
    import mlflow.sklearn
    import skops.io as sio

    fit, _, rows = split_incoming()
    data = pd.concat([pd.read_csv(TRAIN_PATH), fit], ignore_index=True)
    X, y = data.drop(columns=[TARGET]), data[TARGET]

    # Те же гиперпараметры, что у лучшей модели на треке 1
    board = pd.read_csv(ROOT / "reports" / "experiments.csv")
    params = ast.literal_eval(board.loc[board["model"] == "hist_gb", "best_params"].iloc[0])
    pipe = create_pipeline(HistGradientBoostingClassifier(random_state=RANDOM_STATE))
    pipe.set_params(**{f"model__{k}": v for k, v in params.items()})
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    threshold = best_threshold(
        y, cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]
    )
    pipe.fit(X, y)
    joblib.dump(pipe, CANDIDATE_PATH)

    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
    mlflow.set_experiment("pd-model-retrain")
    with mlflow.start_run(run_name="retrain") as run:
        mlflow.log_params(
            {**params, "threshold": threshold, "rows": len(data), "new_rows": len(fit)}
        )
        # Свои классы пайплайна (FeatureEngineer) MLflow нужно отметить как доверенные
        trusted = sio.get_untrusted_types(data=sio.dumps(pipe))
        mlflow.sklearn.log_model(
            pipe, name="model", input_example=X.head(3), skops_trusted_types=trusted
        )
    save(
        "train",
        {
            "строк": len(data),
            "из них новых": len(fit),
            "параметры": params,
            "порог": threshold,
            "mlflow_run": run.info.run_id,
        },
    )


# Автотесты кандидата перед выкаткой
def validate():
    current, candidate = joblib.load(MODEL_PATH), joblib.load(CANDIDATE_PATH)
    _, new_check, rows = split_incoming()
    test = pd.read_csv(TEST_PATH)
    old = test.drop(index=rows)  # клиенты test, которых не было в новых данных
    sample = pd.read_csv(ROOT / "tests" / "data" / "sample.csv").drop(columns=[TARGET])
    proba = candidate.predict_proba(sample)[:, 1]

    result = {
        "ROC-AUC на новых, текущая": auc(current, new_check),
        "ROC-AUC на новых, кандидат": auc(candidate, new_check),
        "ROC-AUC на старых, текущая": auc(current, old),
        "ROC-AUC на старых, кандидат": auc(candidate, old),
    }
    tests = {
        "вероятности от 0 до 1": bool(((proba >= 0) & (proba <= 1)).all()),
        f"на новых не ниже {MIN_AUC}": result["ROC-AUC на новых, кандидат"] >= MIN_AUC,
        "на новых лучше текущей": result["ROC-AUC на новых, кандидат"]
        > result["ROC-AUC на новых, текущая"],
        f"на старых хуже не больше чем на {MAX_OLD_DROP}": result["ROC-AUC на старых, кандидат"]
        >= result["ROC-AUC на старых, текущая"] - MAX_OLD_DROP,
    }
    result["автотесты"] = tests
    result["кандидат принят"] = all(tests.values())
    save("validate", result)
    if not result["кандидат принят"]:
        sys.exit(1)


# Регистрация в MLflow и canary. Без кластера (локальный Airflow) canary делает CI после коммита модели
def deploy():
    import mlflow

    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
    run_id = load("train")["mlflow_run"]
    version = mlflow.register_model(f"runs:/{run_id}/model", "pd-model")
    mlflow.MlflowClient().set_registered_model_alias("pd-model", "canary", version.version)

    tag = os.environ.get("CANARY_TAG")
    if tag and shutil.which("kubectl"):
        subprocess.run(["bash", "scripts/canary.sh", tag], cwd=ROOT, check=True)
        canary = f"canary.sh {tag} выполнен"
    else:
        canary = "кластера нет: модель-кандидат ждёт коммита, canary 20/50/100% запустит CI"
    save(
        "deploy",
        {
            "MLflow": f"pd-model версия {version.version}, alias canary",
            "canary": canary,
        },
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["new-data", "check", "train", "validate", "deploy"])
    parser.add_argument("--scenario", choices=list(SCENARIOS), default="concept")
    args = parser.parse_args()
    if args.step == "new-data":
        new_data(args.scenario)
    else:
        {"check": check, "train": train, "validate": validate, "deploy": deploy}[args.step]()


if __name__ == "__main__":
    main()
