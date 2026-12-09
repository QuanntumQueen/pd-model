# Проверка корректности конвертации(ответы PyTorch и ONNX Runtime на test должны совпадать)


import json
import sys
from pathlib import Path
import numpy as np
import onnxruntime as ort
from sklearn.metrics import roc_auc_score
from src.nn.artifacts import NN_METRICS_PATH, ONNX_PATH, load_test_features, load_torch_model
from src.nn.train_nn import predict_proba

TOLERANCE = 1e-4  # допустимое отличие вероятностей


def onnx_predict(path, X):
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return session.run(["pd"], {"features": X})[0]


def main(path=ONNX_PATH, tolerance=TOLERANCE):
    X, y = load_test_features()
    with open(NN_METRICS_PATH, encoding="utf-8") as f:
        threshold = json.load(f)["threshold"]

    torch_proba = predict_proba(load_torch_model(), X)
    onnx_proba = onnx_predict(path, X)

    max_diff = float(np.abs(torch_proba - onnx_proba).max())
    same_class = float(((torch_proba >= threshold) == (onnx_proba >= threshold)).mean())
    print(f"Модель:                     {Path(path).name}")
    print(f"Клиентов в test:            {len(X)}")
    print(f"Макс. отличие вероятностей: {max_diff:.2e} (допустимо {tolerance:.0e})")
    print(f"Совпадение классов:         {same_class:.2%}")
    print(
        f"ROC-AUC PyTorch / ONNX:     {roc_auc_score(y, torch_proba):.4f} / "
        f"{roc_auc_score(y, onnx_proba):.4f}"
    )

    ok = max_diff <= tolerance and same_class == 1.0
    print("OK: конвертация корректна" if ok else "ОШИБКА: ответы моделей расходятся")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ONNX_PATH)
