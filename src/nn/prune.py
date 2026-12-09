# Прунинг нейросети: обнуление малозначимых весов и его влияние на качество


import copy
import io
import zlib
import pandas as pd
import torch
from sklearn.metrics import roc_auc_score
from torch import nn
from torch.nn.utils import prune
from src.config import ROOT
from src.nn.artifacts import load_test_features, load_torch_model
from src.nn.train_nn import predict_proba

AMOUNTS = [0.0, 0.3, 0.5, 0.7, 0.9]  # доля обнуляемых весов
REPORT_PATH = ROOT / "reports" / "nn_pruning.csv"


# Размер весов после сжатия(нули хорошо сжимаются, так прунинг уменьшает модель при хранении)
def compressed_kb(model):
    buffer = io.BytesIO()
    torch.save(model.state_dict(), buffer)
    return len(zlib.compress(buffer.getvalue(), 9)) / 1024


def main():
    X, y = load_test_features()
    base = load_torch_model()
    rows = []
    for amount in AMOUNTS:
        model = copy.deepcopy(base)
        layers = [(m, "weight") for m in model.modules() if isinstance(m, nn.Linear)]
        if amount > 0:
            prune.global_unstructured(layers, pruning_method=prune.L1Unstructured, amount=amount)
            for module, name in layers:
                prune.remove(module, name)
        total = sum(m.weight.numel() for m, _ in layers)
        zeros = sum(int((m.weight == 0).sum()) for m, _ in layers)
        rows.append(
            {
                "pruned_share": amount,
                "zero_weights": round(zeros / total, 3),
                "test_roc_auc": round(roc_auc_score(y, predict_proba(model, X)), 4),
                "compressed_kb": round(compressed_kb(model), 1),
            }
        )
    report = pd.DataFrame(rows)
    report.to_csv(REPORT_PATH, index=False)
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
