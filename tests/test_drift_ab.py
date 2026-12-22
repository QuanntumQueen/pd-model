# Тесты этапа 6: сценарии дрейфа, правило переобучения, статистика A/B
import numpy as np
import pandas as pd

from src.monitoring.ab_test import bootstrap_auc_diff, two_proportions
from src.monitoring.drift import AUC_DROP, concept_drift, decide, light_drift

SAMPLE = "tests/data/sample.csv"


def test_light_drift_lowers_limits():
    df = pd.read_csv(SAMPLE)
    assert (light_drift(df)["LIMIT_BAL"] < df["LIMIT_BAL"]).all()


# Concept drift меняет только метки, признаки остаются прежними
def test_concept_drift_changes_only_target():
    df = pd.read_csv(SAMPLE)
    drifted = concept_drift(df)
    assert drifted["default"].mean() > df["default"].mean()
    pd.testing.assert_frame_equal(drifted.drop(columns=["default"]), df.drop(columns=["default"]))


def test_decide():
    assert decide(0.0, 0.77, 0.776) == (False, "всё в норме")
    assert decide(0.5, 0.77, 0.776)[0]
    assert decide(0.0, 0.776 - AUC_DROP - 0.01, 0.776)[0]


# Одинаковые модели: разница ROC-AUC около нуля
def test_bootstrap_same_model():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 500)
    p = rng.random(500)
    diff, low, high = bootstrap_auc_diff(y, p, p, n_boot=50)
    assert diff == 0 and low <= 0 <= high


def test_two_proportions():
    assert two_proportions(10, 100, 10, 100) == 1.0
    assert two_proportions(10, 1000, 100, 1000) < 0.05
