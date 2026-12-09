# Обучение нейросети для оценки вероятности дефолта

import json
import time
import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from src.config import RANDOM_STATE, ROOT, TARGET, TEST_PATH, TRAIN_PATH
from src.features.build_features import FeatureEngineer
from src.models.metrics import best_threshold, compute_metrics
from src.models.pipeline import create_preprocessor
from src.nn.model import CreditNet

PREPROCESSOR_PATH = ROOT / "models" / "nn_preprocessor.pkl"
MODEL_PATH = ROOT / "models" / "nn_model.pt"
METRICS_PATH = ROOT / "reports" / "nn_metrics.json"

HIDDEN = (64, 32)
EPOCHS = 60
BATCH_SIZE = 256
LR = 1e-3
PATIENCE = 8


# Предобработка из 1 задания: новые признаки, пропуски, масштаб, OHE
def build_preprocessor():
    return Pipeline([("features", FeatureEngineer()), ("preprocessor", create_preprocessor())])


# Результат предобработки - массив float32 для сети
def to_array(matrix):
    if hasattr(matrix, "toarray"):
        matrix = matrix.toarray()
    return np.asarray(matrix, dtype=np.float32)


# Вероятность дефолта
def predict_proba(model, X):
    model.eval()
    with torch.no_grad():
        return torch.sigmoid(model(torch.from_numpy(X))).numpy()


def main():
    torch.manual_seed(RANDOM_STATE)
    np.random.seed(RANDOM_STATE)

    train, test = pd.read_csv(TRAIN_PATH), pd.read_csv(TEST_PATH)
    X_full, y_full = train.drop(columns=[TARGET]), train[TARGET].to_numpy()
    X_test_raw, y_test = test.drop(columns=[TARGET]), test[TARGET].to_numpy()

    # Валидация из train: по ней ранняя остановка и порог, test не участвует
    X_tr_raw, X_val_raw, y_tr, y_val = train_test_split(
        X_full, y_full, test_size=0.2, random_state=RANDOM_STATE, stratify=y_full
    )
    prep = build_preprocessor().fit(X_tr_raw)
    X_tr = to_array(prep.transform(X_tr_raw))
    X_val = to_array(prep.transform(X_val_raw))
    X_test = to_array(prep.transform(X_test_raw))

    model = CreditNet(n_features=X_tr.shape[1], hidden=HIDDEN)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    loss_fn = nn.BCEWithLogitsLoss()
    data = TensorDataset(torch.from_numpy(X_tr), torch.from_numpy(y_tr.astype(np.float32)))
    loader = DataLoader(data, batch_size=BATCH_SIZE, shuffle=True)

    best_auc, best_state, best_epoch, bad_epochs = 0.0, None, 0, 0
    start = time.time()
    for epoch in range(1, EPOCHS + 1):
        model.train()
        for xb, yb in loader:
            optimizer.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            optimizer.step()

        val_auc = roc_auc_score(y_val, predict_proba(model, X_val))
        if val_auc > best_auc:
            best_auc, best_epoch, bad_epochs = val_auc, epoch, 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            bad_epochs += 1
        print(f"  эпоха {epoch:2d}: val ROC-AUC {val_auc:.4f}", flush=True)
        if bad_epochs >= PATIENCE:
            print(f"  остановка: {PATIENCE} эпох без улучшения", flush=True)
            break
    fit_time = time.time() - start

    model.load_state_dict(best_state)
    threshold = best_threshold(y_val, predict_proba(model, X_val))
    test_metrics = compute_metrics(y_test, predict_proba(model, X_test), threshold)

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(prep, PREPROCESSOR_PATH)
    torch.save(
        {"state_dict": model.state_dict(), "n_features": X_tr.shape[1], "hidden": HIDDEN},
        MODEL_PATH,
    )

    metrics = {
        "model": "credit_net",
        "val_roc_auc": round(best_auc, 4),
        **{f"test_{k}": round(float(v), 4) for k, v in test_metrics.items() if k != "threshold"},
        "threshold": threshold,
        "best_epoch": best_epoch,
        "n_features": X_tr.shape[1],
        "fit_time_sec": round(fit_time, 1),
    }
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
