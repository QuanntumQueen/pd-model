# Нагрузочный тест staging: форма и обе версии модели.
# Запуск: locust -f tests/load/locust_staging.py --headless -u 10 -r 2 -t 60s --host http://localhost

from locust import HttpUser, between, events, task

# Клиент с просрочкой 2 месяца, как в smoke-тесте
CLIENT = {
    "LIMIT_BAL": 50000,
    "SEX": 2,
    "EDUCATION": 2,
    "MARRIAGE": 1,
    "AGE": 35,
    "PAY_0": 2,
    "PAY_2": 2,
    "PAY_3": 0,
    "PAY_4": 0,
    "PAY_5": 0,
    "PAY_6": 0,
    "BILL_AMT1": 46000,
    "BILL_AMT2": 45000,
    "BILL_AMT3": 44000,
    "BILL_AMT4": 40000,
    "BILL_AMT5": 38000,
    "BILL_AMT6": 36000,
    "PAY_AMT1": 0,
    "PAY_AMT2": 1500,
    "PAY_AMT3": 1500,
    "PAY_AMT4": 1500,
    "PAY_AMT5": 1500,
    "PAY_AMT6": 1500,
}

# Пороги для CI
MAX_FAIL_RATIO = 0.01
MAX_P95_MS = 500


class Client(HttpUser):
    wait_time = between(0.5, 1)

    @task(3)
    def predict_v2(self):
        self.client.post("/api/v2/predict", json=CLIENT, name="v2/predict")

    @task(1)
    def predict_v1(self):
        self.client.post("/api/predict", json=CLIENT, name="v1/predict")

    @task(1)
    def form(self):
        self.client.get("/", name="форма")


# Если пороги превышены, locust завершится с кодом 1 и CI упадёт
@events.quitting.add_listener
def check_thresholds(environment, **kwargs):
    total = environment.stats.total
    p95 = total.get_response_time_percentile(0.95)
    print(f"ошибок: {total.fail_ratio:.2%}, p95: {p95} мс")
    if total.fail_ratio > MAX_FAIL_RATIO or p95 > MAX_P95_MS:
        print("пороги превышены")
        environment.process_exit_code = 1
