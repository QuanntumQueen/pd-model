# Пути к файлам нейросети и загрузка сохранённой модели и данных

import joblib
import pandas as pd
import torch
from src.config import ROOT, TARGET, TEST_PATH
from src.nn.model import CreditNet
from src.nn.train_nn import MODEL_PATH, PREPROCESSOR_PATH, to_array

ONNX_PATH = ROOT / "models" / "nn_model.onnx"
ONNX_INT8_PATH = ROOT / "models" / "nn_model_int8.onnx"
NN_METRICS_PATH = ROOT / "reports" / "nn_metrics.json"


# Сеть PyTorch из сохранённых весов
def load_torch_model(path=MODEL_PATH):
    checkpoint = torch.load(path, map_location="cpu")
    model = CreditNet(checkpoint["n_features"], hidden=tuple(checkpoint["hidden"]))
    model.load_state_dict(checkpoint["state_dict"])
    return model.eval()


# Test после той же предобработки, что при обучении
def load_test_features():
    prep = joblib.load(PREPROCESSOR_PATH)
    test = pd.read_csv(TEST_PATH)
    return to_array(prep.transform(test.drop(columns=[TARGET]))), test[TARGET].to_numpy()
