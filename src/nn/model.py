# Нейросеть - оценка вероятности дефолта (PyTorch)
from torch import nn


# Полносвязная сеть, где скрытые слои с ReLU и Dropout, на выходе логит дефолта
class CreditNet(nn.Module):
    def __init__(self, n_features, hidden=(64, 32), dropout=0.2):
        super().__init__()
        layers = []
        size = n_features
        for h in hidden:
            layers += [nn.Linear(size, h), nn.ReLU(), nn.Dropout(dropout)]
            size = h
        layers.append(nn.Linear(size, 1))
        self.net = nn.Sequential(*layers)

    def forward(self, x):
        return self.net(x).squeeze(-1)
