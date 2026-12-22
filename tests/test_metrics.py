# Тесты метрик Prometheus и журнала предсказаний (src/api/metrics.py)
import json
import logging

import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression

import src.api.app as api
from src.api.schemas import EXAMPLE
from src.config import TARGET
from src.models.pipeline import create_pipeline


@pytest.fixture
def client(sample_df):
    X, y = sample_df.drop(columns=[TARGET]), sample_df[TARGET]
    api.state["model"] = create_pipeline(LogisticRegression(max_iter=1000)).fit(X, y)
    api.state["threshold"] = 0.5
    yield TestClient(api.app)
    api.state.clear()


def test_metrics_endpoint_is_text(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")


def test_prediction_is_counted(client):
    client.post("/predict", json=EXAMPLE)
    text = client.get("/metrics").text
    assert "pd_predictions_total{default_class=" in text
    assert 'model="v1"' in text
    assert 'pd_probability_bucket{le="0.5",model="v1"}' in text
    assert 'http_requests_total{method="POST",path="/predict",status="200"}' in text


def test_bad_request_is_counted_as_422(client):
    client.post("/predict", json=dict(EXAMPLE, SEX=3))
    text = client.get("/metrics").text
    assert 'path="/predict",status="422"' in text


def test_metrics_requests_are_not_counted(client):
    client.get("/metrics")
    assert 'path="/metrics"' not in client.get("/metrics").text


def test_prediction_is_logged_as_json(client, caplog):
    logger = logging.getLogger("pd_model")
    logger.addHandler(caplog.handler)
    try:
        client.post("/predict", json=EXAMPLE)
    finally:
        logger.removeHandler(caplog.handler)
    event = json.loads(caplog.records[-1].getMessage())
    assert event["event"] == "prediction"
    assert event["model"] == "v1"
    assert 0 <= event["pd"] <= 1
