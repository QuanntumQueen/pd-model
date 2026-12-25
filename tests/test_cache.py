# Тесты кэша Redis (src/api/cache.py). Вместо настоящего Redis используется fakeredis
import fakeredis
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression

import src.api.app as api
from src.api import cache
from src.api.schemas import EXAMPLE
from src.config import TARGET
from src.models.pipeline import create_pipeline


# Модель-счётчик: запоминает, сколько раз её вызвали
class CountingModel:
    def __init__(self, model):
        self.model, self.calls = model, 0

    def predict_proba(self, X):
        self.calls += 1
        return self.model.predict_proba(X)


@pytest.fixture
def api_client(sample_df, monkeypatch):
    X, y = sample_df.drop(columns=[TARGET]), sample_df[TARGET]
    api.state["model"] = CountingModel(create_pipeline(LogisticRegression(max_iter=1000)).fit(X, y))
    api.state["threshold"] = 0.5
    yield TestClient(api.app)
    api.state.clear()
    cache._state.clear()


def test_second_request_comes_from_cache(api_client, monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://fake")
    cache._state["client"] = fakeredis.FakeRedis()
    first = api_client.post("/predict", json=EXAMPLE).json()
    second = api_client.post("/predict", json=EXAMPLE).json()
    assert first == second
    assert api.state["model"].calls == 1


def test_without_redis_model_is_called_every_time(api_client, monkeypatch):
    monkeypatch.delenv("REDIS_URL", raising=False)
    api_client.post("/predict", json=EXAMPLE)
    api_client.post("/predict", json=EXAMPLE)
    assert api.state["model"].calls == 2


# Redis недоступен: сервис всё равно отвечает
def test_redis_down_does_not_break_api(api_client, monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://fake")
    broken = fakeredis.FakeRedis()
    broken.connected = False
    cache._state["client"] = broken
    r = api_client.post("/predict", json=EXAMPLE)
    assert r.status_code == 200


def test_key_depends_on_model_version_and_data():
    a = cache.make_key("v1", "1", EXAMPLE)
    assert a != cache.make_key("v1", "2", EXAMPLE)
    assert a != cache.make_key("v1", "1", dict(EXAMPLE, AGE=50))
    assert a == cache.make_key("v1", "1", dict(EXAMPLE))
