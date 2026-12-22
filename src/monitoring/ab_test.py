# A/B-тест моделей v1 (HistGB) и v2 (нейросеть ONNX)
# Запуск: python -m src.monitoring.ab_test
# 1) Обе модели на одних и тех же клиентах test: разница ROC-AUC с доверительным интервалом (бутстрэп)
# 2) Имитация живого A/B: клиенты случайно делятся пополам, каждую половину обслуживает своя модель

import json

import joblib
import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.metrics import roc_auc_score

from src.config import ROOT, TARGET, TEST_PATH

MODEL_PATH = ROOT / "models" / "model.pkl"
REPORT_PATH = ROOT / "reports" / "ab_test.json"
N_BOOT = 1000
ALPHA = 0.05


# Разница ROC-AUC (v2 - v1) на одних и тех же клиентах: среднее и 95% интервал
def bootstrap_auc_diff(y, p1, p2, n_boot=N_BOOT, seed=42):
    rng = np.random.default_rng(seed)
    y, p1, p2 = np.asarray(y), np.asarray(p1), np.asarray(p2)
    diffs = []
    for _ in range(n_boot):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        diffs.append(roc_auc_score(y[i], p2[i]) - roc_auc_score(y[i], p1[i]))
    diffs = np.array(diffs)
    low, high = np.percentile(diffs, [2.5, 97.5])
    return float(diffs.mean()), float(low), float(high)


# z-тест для двух долей: p-value двусторонний
def two_proportions(bad1, n1, bad2, n2):
    p1, p2 = bad1 / n1, bad2 / n2
    p = (bad1 + bad2) / (n1 + n2)
    se = np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se if se > 0 else 0.0
    return float(2 * (1 - norm.cdf(abs(z))))


# Итоги группы: сколько одобрено и сколько дефолтов среди одобренных
def group_stats(y, pd_, threshold):
    approved = pd_ < threshold
    return {
        "клиентов": int(len(y)),
        "одобрено": int(approved.sum()),
        "доля одобренных": round(float(approved.mean()), 3),
        "дефолтов среди одобренных": int(y[approved].sum()),
        "доля дефолтов среди одобренных": round(float(y[approved].mean()), 3),
    }


def main():
    from src.api.onnx_predictor import OnnxPredictor

    test = pd.read_csv(TEST_PATH)
    X, y = test.drop(columns=[TARGET]), test[TARGET].to_numpy()
    v1, v2 = joblib.load(MODEL_PATH), OnnxPredictor()
    p1, p2 = v1.predict_proba(X)[:, 1], np.asarray(v2.predict_proba(X)).ravel()
    t1 = json.loads((ROOT / "reports" / "metrics.json").read_text())["threshold"]
    t2 = v2.threshold

    # 1. Одни и те же клиенты
    diff, low, high = bootstrap_auc_diff(y, p1, p2)
    offline = {
        "ROC-AUC v1": round(roc_auc_score(y, p1), 4),
        "ROC-AUC v2": round(roc_auc_score(y, p2), 4),
        "разница v2 - v1": round(diff, 4),
        "95% интервал": [round(low, 4), round(high, 4)],
        "значимо": bool(low > 0 or high < 0),
    }

    # 2. Живой A/B: половина клиентов на v1, половина на v2
    group_b = np.random.default_rng(7).random(len(y)) < 0.5
    a = group_stats(y[~group_b], p1[~group_b], t1)
    b = group_stats(y[group_b], p2[group_b], t2)
    p_value = two_proportions(
        a["дефолтов среди одобренных"], a["одобрено"], b["дефолтов среди одобренных"], b["одобрено"]
    )
    online = {
        "группа A (v1)": a,
        "группа B (v2)": b,
        "p-value": round(p_value, 4),
        "значимо": bool(p_value < ALPHA),
    }

    # Решение: переходим на v2, только если она значимо лучше
    v2_better = (offline["значимо"] and diff > 0) or (
        online["значимо"]
        and b["доля дефолтов среди одобренных"] < a["доля дефолтов среди одобренных"]
    )
    if v2_better:
        decision = "перейти на v2"
    elif offline["значимо"]:
        decision = "оставить v1: она значимо лучше"
    else:
        decision = "оставить v1: значимой разницы нет"

    result = {"одни и те же клиенты": offline, "A/B 50/50": online, "решение": decision}
    REPORT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
