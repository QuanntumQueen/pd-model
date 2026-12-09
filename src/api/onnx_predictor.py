# Нейросеть в формате ONNX для сервиса (без PyTorch, только ONNX Runtime)

import json
import os
import joblib
import numpy as np
import onnxruntime as ort
from src.config import ROOT

PREPROCESSOR_PATH = ROOT / "models" / "nn_preprocessor.pkl"
NN_MODEL_PATH = ROOT / "models" / os.getenv("NN_MODEL_FILE", "nn_model.onnx")
NN_METRICS_PATH = ROOT / "reports" / "nn_metrics.json"


class OnnxPredictor:
    def __init__(self, model_path=NN_MODEL_PATH, n_threads=1):
        self.preprocessor = joblib.load(PREPROCESSOR_PATH)
        options = ort.SessionOptions()
        options.intra_op_num_threads = n_threads  # по замерам одного потока достаточно
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(model_path), options, providers=["CPUExecutionProvider"]
        )
        self.model_name = model_path.name
        with open(NN_METRICS_PATH, encoding="utf-8") as f:
            self.threshold = json.load(f)["threshold"]

    # Вероятности дефолта для таблицы клиентов
    def predict_proba(self, df):
        X = self.preprocessor.transform(df)
        if hasattr(X, "toarray"):
            X = X.toarray()
        X = np.asarray(X, dtype=np.float32)
        return self.session.run(["pd"], {"features": X})[0]
