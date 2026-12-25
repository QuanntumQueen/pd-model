# REST API модели вероятности дефолта. Запуск: uvicorn src.api.app:app --port 8000

import json
import os
import joblib
import pandas as pd
from fastapi import FastAPI
from src.api import cache
from src.api.metrics import metrics_response, record_prediction, track_requests
from src.api.onnx_predictor import NN_MODEL_PATH, OnnxPredictor
from src.api.schemas import Client, Prediction
from src.config import ROOT

MODEL_PATH = ROOT / "models" / "model.pkl"
METRICS_PATH = ROOT / "reports" / "metrics.json"
NN_BACKEND = os.getenv("NN_BACKEND", "onnx")  # onnx (CPU) или torch-cuda (GPU)

app = FastAPI(title="PD-модель: вероятность дефолта по кредитной карте", version="2.0")
app.middleware("http")(track_requests)
state = {}
nn_state = {}


# Загружает модель и порог 1 раз, при первом запросе
def load_model():
    if "model" not in state:
        state["model"] = joblib.load(MODEL_PATH)
        with open(METRICS_PATH, encoding="utf-8") as f:
            state["threshold"] = json.load(f)["threshold"]
    return state["model"], state["threshold"]


# Нейросеть загружается 1 раз, при первом запросе к /v2/predict
def load_nn():
    if "predictor" not in nn_state:
        if NN_BACKEND == "torch-cuda":
            from src.api.torch_predictor import TorchPredictor  # PyTorch нужен только для GPU

            nn_state["predictor"] = TorchPredictor("cuda")
        else:
            nn_state["predictor"] = OnnxPredictor()
    return nn_state["predictor"]


# Проверка работы сервиса
@app.get("/")
def health():
    return {"status": "ok"}


# Метрики для Prometheus
@app.get("/metrics", include_in_schema=False)
def metrics():
    return metrics_response()


# Ответ из кэша, если он там есть, иначе считает модель и кладёт ответ в кэш
def cached_predict(name, version, data, compute):
    answer = cache.get(name, version, data)
    if answer is None:
        answer = compute()
        cache.put(name, version, data, answer)
    record_prediction(name, answer["default_probability"], answer["default_class"])
    return Prediction(**answer)


# v1 HistGradientBoosting (первый проект)
@app.post("/predict", response_model=Prediction)
def predict(client: Client):
    model, threshold = load_model()
    data = client.model_dump()

    def compute():
        proba = float(model.predict_proba(pd.DataFrame([data]))[0, 1])
        return {
            "default_class": int(proba >= threshold),
            "default_probability": round(proba, 4),
            "threshold": threshold,
        }

    return cached_predict("v1", cache.model_version(MODEL_PATH), data, compute)


# v2 нейросеть (ONNX на CPU или PyTorch на GPU)
@app.post("/v2/predict", response_model=Prediction)
def predict_v2(client: Client):
    predictor = load_nn()
    data = client.model_dump()

    def compute():
        proba = float(predictor.predict_proba(pd.DataFrame([data]))[0])
        return {
            "default_class": int(proba >= predictor.threshold),
            "default_probability": round(proba, 4),
            "threshold": predictor.threshold,
        }

    return cached_predict("v2", cache.model_version(NN_MODEL_PATH), data, compute)
