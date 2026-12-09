# Сценарий нагрузочного теста API (Locust)
# Запуск: locust -f tests/load/locustfile.py --host http://127.0.0.1:8000 --tags v2

import random
from locust import HttpUser, between, tag, task
from src.api.schemas import EXAMPLE


# Случайная заявка: пример с разными лимитом, возрастом и статусом платежей
def random_client():
    client = dict(EXAMPLE)
    client["LIMIT_BAL"] = random.choice([20000, 50000, 100000, 200000, 500000])
    client["AGE"] = random.randint(21, 70)
    client["PAY_0"] = random.choice([-1, 0, 1, 2])
    client["PAY_2"] = random.choice([-1, 0, 1, 2])
    return client


class CreditUser(HttpUser):
    wait_time = between(0.01, 0.05)  # пауза между запросами одного пользователя, сек.

    @tag("v1")
    @task
    def predict_v1(self):
        self.client.post("/predict", json=random_client(), name="/predict")

    @tag("v2")
    @task
    def predict_v2(self):
        self.client.post("/v2/predict", json=random_client(), name="/v2/predict")
