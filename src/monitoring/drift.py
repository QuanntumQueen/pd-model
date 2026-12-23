# Дрейф данных и качество модели: Evidently (новый API 0.7)
# Запуск: python -m src.monitoring.drift
# Эталон: train. Новые данные: test, разбитый на 5 случайных партий («недель») с разными сценариями,
# и шестая неделя: клиенты 45+ из того же test, настоящий сдвиг без изменений в данных

import json

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from src.config import ROOT, TARGET, TEST_PATH, TRAIN_PATH  # noqa: E402
from src.features.build_features import add_features  # noqa: E402
from src.monitoring.psi import FEATURES, simulate_drift  # noqa: E402

MODEL_PATH = ROOT / "models" / "model.pkl"
REPORT_DIR = ROOT / "reports" / "drift"
METRICS_PATH = ROOT / "reports" / "metrics.json"
NN_METRICS_PATH = ROOT / "reports" / "nn_metrics.json"
# Файл метрик для дашборда «Дрейф»: его читает node-exporter, а дальше Prometheus и Grafana
PROM_PATH = ROOT / "deployment" / "monitoring" / "textfile" / "drift.prom"

# Признаки, по которым смотрим дрейф, и прогноз модели
COLUMNS = FEATURES + ["pd"]

# Когда нужно переобучение
DRIFT_SHARE = 0.3  # доля «уехавших» столбцов
AUC_DROP = 0.05  # падение ROC-AUC относительно test


# Лёгкий дрейф: лимиты снижены на 15%
def light_drift(df):
    df = df.copy()
    df["LIMIT_BAL"] = df["LIMIT_BAL"] * 0.85
    return df


# Concept drift: признаки те же, но часть клиентов с высокой загрузкой лимита и без просрочек
# стала уходить в дефолт (например, после роста ставок). Модель об этом не знает
def concept_drift(df, share=0.5, seed=42):
    df = df.copy()
    util = df["BILL_AMT1"] / df["LIMIT_BAL"]
    risky = df.index[(util > 0.8) & (df["PAY_0"] <= 0) & (df[TARGET] == 0)]
    flip = pd.Series(risky).sample(frac=share, random_state=seed)
    df.loc[flip, TARGET] = 1
    return df


SCENARIOS = {
    "неделя 1: без изменений": lambda df: df,
    "неделя 2: лёгкий дрейф": light_drift,
    "неделя 3: сильный дрейф": simulate_drift,
    "неделя 4: умеренный concept drift": concept_drift,
    "неделя 5: сильный concept drift": lambda df: concept_drift(df, share=0.9),
}
OLDER = "неделя 6: клиенты 45+"


# Партии по неделям: 5 случайных частей test со сценариями и клиенты 45+ без изменений
def make_batches(test):
    parts = np.array_split(test.sample(frac=1, random_state=42), len(SCENARIOS))
    batches = [
        (name, f(p.reset_index(drop=True))) for (name, f), p in zip(SCENARIOS.items(), parts)
    ]
    batches.append((OLDER, test[test["AGE"] >= 45].reset_index(drop=True)))
    return batches


# Таблица для Evidently: признаки мониторинга, прогноз и метка
def prepare(df, model):
    out = add_features(df)[FEATURES].copy()
    out["pd"] = model.predict_proba(df.drop(columns=[TARGET]))[:, 1]
    out[TARGET] = df[TARGET].values
    return out


# Отчёт о дрейфе: доля и список «уехавших» столбцов
def data_drift(reference, current, html=None):
    from evidently import Report
    from evidently.presets import DataDriftPreset

    snapshot = Report([DataDriftPreset()]).run(
        current_data=current[COLUMNS], reference_data=reference[COLUMNS]
    )
    if html:
        snapshot.save_html(str(html))
    share, drifted = 0.0, []
    for m in snapshot.dict()["metrics"]:
        name = m["metric_name"]
        if name.startswith("DriftedColumnsCount"):
            share = float(m["value"]["share"])
        elif name.startswith("ValueDrift"):
            column = name.split("column=")[1].split(",")[0]
            method = name.split("method=")[1].split(",")[0]
            threshold = float(name.split("threshold=")[1].rstrip(")"))
            value = float(m["value"])
            # Для p-value дрейф, если меньше порога, для расстояний — если больше
            if (
                (value < threshold)
                if "p_value" in method or "test" in method.lower()
                else (value >= threshold)
            ):
                drifted.append(column)
    return share, drifted


# Отчёт о качестве классификации: новые данные против test
def quality_report(reference, current, html):
    from evidently import BinaryClassification, DataDefinition, Dataset, Report
    from evidently.presets import ClassificationPreset

    definition = DataDefinition(
        classification=[BinaryClassification(target=TARGET, prediction_probas="pd")],
        numerical_columns=FEATURES,
    )
    snapshot = Report([ClassificationPreset()]).run(
        Dataset.from_pandas(current, data_definition=definition),
        Dataset.from_pandas(reference, data_definition=definition),
    )
    snapshot.save_html(str(html))


# Решение: нужно ли переобучать модель
def decide(drift_share, auc, base_auc):
    reasons = []
    if drift_share >= DRIFT_SHARE:
        reasons.append(f"дрейф данных {drift_share:.0%}")
    if base_auc - auc > AUC_DROP:
        reasons.append(f"ROC-AUC упал на {base_auc - auc:.3f}")
    return bool(reasons), ", ".join(reasons) or "всё в норме"


# Итоги по неделям в формате Prometheus: каждая метрика одним блоком, как требует node-exporter
def write_metrics(summary, path=PROM_PATH):
    rows = summary.to_dict("records")
    metrics = [
        ("pd_drift_share", "Доля столбцов с дрейфом", "дрейф, доля столбцов", None),
        ("pd_drift_roc_auc", "ROC-AUC модели на партии", "ROC-AUC v1", "v1"),
        ("pd_drift_roc_auc", None, "ROC-AUC v2", "v2"),
        ("pd_drift_default_rate", "Доля дефолтов в партии", "доля дефолтов", None),
        ("pd_drift_retrain", "Нужно ли переобучение (1 да, 0 нет)", "переобучение", None),
    ]
    lines = []
    for name, help_text, column, model in metrics:
        if help_text:
            lines += [f"# HELP {name} {help_text}", f"# TYPE {name} gauge"]
        for week, row in enumerate(rows, start=1):
            value = row[column]
            if column == "переобучение":
                value = int(value == "да")
            if value is None or pd.isna(value):
                continue
            labels = f'week="{week}"' + (f',model="{model}"' if model else "")
            lines.append(f"{name}{{{labels}}} {value}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_nn():
    try:
        from src.api.onnx_predictor import OnnxPredictor

        return OnnxPredictor()
    except Exception as e:  # Без onnxruntime считаем только v1
        print("v2 пропущена:", e)
        return None


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    model, nn = joblib.load(MODEL_PATH), load_nn()
    base_auc = json.loads(METRICS_PATH.read_text())["test_roc_auc"]
    base_auc_v2 = json.loads(NN_METRICS_PATH.read_text())["test_roc_auc"]

    train, test = pd.read_csv(TRAIN_PATH), pd.read_csv(TEST_PATH)
    reference = prepare(train, model)
    baseline = prepare(test, model)

    rows = []
    for name, batch in make_batches(test):
        current = prepare(batch, model)
        week = len(rows) + 1
        # HTML-отчёты только для недель 3 и 6: каждый весит несколько МБ
        html = REPORT_DIR / f"data_drift_week{week}.html" if week in (3, 6) else None
        share, drifted = data_drift(reference, current, html)
        auc = roc_auc_score(current[TARGET], current["pd"])
        auc_v2 = (
            roc_auc_score(batch[TARGET], nn.predict_proba(batch.drop(columns=[TARGET])))
            if nn
            else None
        )
        retrain, reason = decide(share, auc, base_auc)
        rows.append(
            {
                "партия": name,
                "клиентов": len(batch),
                "доля дефолтов": round(batch[TARGET].mean(), 3),
                "средняя PD v1": round(current["pd"].mean(), 3),
                "дрейф, доля столбцов": round(share, 2),
                "уехали": ", ".join(drifted) or "-",
                "ROC-AUC v1": round(auc, 3),
                "ROC-AUC v2": round(auc_v2, 3) if auc_v2 is not None else None,
                "переобучение": "да" if retrain else "нет",
                "причина": reason,
            }
        )
        if week == 5:
            quality_report(baseline, current, REPORT_DIR / "model_quality_week5.html")

    summary = pd.DataFrame(rows)
    summary.to_csv(REPORT_DIR / "summary.csv", index=False)
    write_metrics(summary)
    print(summary.to_string(index=False))

    # График: ROC-AUC по неделям и порог переобучения
    fig, ax = plt.subplots(figsize=(8, 4))
    x = range(1, len(rows) + 1)
    ax.plot(x, summary["ROC-AUC v1"], "o-", label="v1 (HistGB)")
    if nn:
        ax.plot(x, summary["ROC-AUC v2"], "s-", label="v2 (нейросеть)")
    ax.axhline(base_auc - AUC_DROP, color="red", ls="--", label="порог переобучения")
    ax.set_xticks(list(x), [f"неделя {i}" for i in x])
    ax.set_ylabel("ROC-AUC")
    ax.set_title("Качество моделей на новых данных")
    ax.legend()
    fig.tight_layout()
    fig.savefig(ROOT / "reports" / "figures" / "drift_auc.png", dpi=120)
    print("v1 на test:", base_auc, "v2 на test:", base_auc_v2)


if __name__ == "__main__":
    main()
