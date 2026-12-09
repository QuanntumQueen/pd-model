# Нейросеть PyTorch на GPU для сервиса (режим NN_BACKEND=torch-cuda, для нагрузочного теста на GPU)

import json
import joblib
import numpy as np
import torch
from src.config import ROOT
from src.nn.model import CreditNet

PREPROCESSOR_PATH = ROOT / "models" / "nn_preprocessor.pkl"
TORCH_MODEL_PATH = ROOT / "models" / "nn_model.pt"
NN_METRICS_PATH = ROOT / "reports" / "nn_metrics.json"


class TorchPredictor:
    def __init__(self, device="cuda"):
        self.preprocessor = joblib.load(PREPROCESSOR_PATH)
        checkpoint = torch.load(TORCH_MODEL_PATH, map_location=device)
        self.model = CreditNet(checkpoint["n_features"], hidden=tuple(checkpoint["hidden"]))
        self.model.load_state_dict(checkpoint["state_dict"])
        self.model.to(device).eval()
        self.device = device
        self.model_name = f"nn_model.pt ({device})"
        with open(NN_METRICS_PATH, encoding="utf-8") as f:
            self.threshold = json.load(f)["threshold"]

    # Вероятности дефолта для таблицы клиентов
    def predict_proba(self, df):
        X = self.preprocessor.transform(df)
        if hasattr(X, "toarray"):
            X = X.toarray()
        X = torch.from_numpy(np.asarray(X, dtype=np.float32)).to(self.device)
        with torch.no_grad():
            return torch.sigmoid(self.model(X)).cpu().numpy()
