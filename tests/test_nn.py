# Тесты нейросети ONNX и endpoint /v2/predict

import numpy as np
from fastapi.testclient import TestClient
from sklearn.metrics import roc_auc_score

from src.api.app import app
from src.api.onnx_predictor import OnnxPredictor
from src.api.schemas import EXAMPLE
from src.config import ROOT, TARGET

INT8_PATH = ROOT / "models" / "nn_model_int8.onnx"


def test_predictor_returns_probabilities(sample_df):
    proba = OnnxPredictor().predict_proba(sample_df.drop(columns=[TARGET]).head(100))
    assert proba.shape == (100,)
    assert ((proba >= 0) & (proba <= 1)).all()


def test_predictor_quality(sample_df):
    proba = OnnxPredictor().predict_proba(sample_df.drop(columns=[TARGET]))
    assert roc_auc_score(sample_df[TARGET], proba) > 0.7


def test_int8_close_to_fp32(sample_df):
    X = sample_df.drop(columns=[TARGET])
    p32 = OnnxPredictor().predict_proba(X)
    p8 = OnnxPredictor(model_path=INT8_PATH).predict_proba(X)
    assert np.abs(p32 - p8).mean() < 0.01


def test_v2_endpoint():
    r = TestClient(app).post("/v2/predict", json=EXAMPLE)
    assert r.status_code == 200
    body = r.json()
    assert body["default_class"] in (0, 1)
    assert 0 <= body["default_probability"] <= 1


def test_v2_rejects_wrong_value():
    r = TestClient(app).post("/v2/predict", json=dict(EXAMPLE, SEX=3))
    assert r.status_code == 422
