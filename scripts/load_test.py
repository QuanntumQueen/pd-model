# Нагрузочное тестирование API на CPU (1 и 2 ядра) и GPU для обеих версий модели (Locust)
# Запуск: python scripts/load_test.py
# Создаёт: reports/load_test.csv, отчёты Locust (CSV и HTML) в reports/load/

import os
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.api.schemas import EXAMPLE  # noqa: E402

OUT_DIR = ROOT / "reports" / "load"
REPORT_PATH = ROOT / "reports" / "load_test.csv"
HOST = "http://127.0.0.1:8000"
USERS, SPAWN_RATE, DURATION = 50, 10, "30s"
LOCUST_CORES = "8-15"  # ядра для Locust, отдельно от сервиса

# (ядер CPU, версия модели, устройство для нейросети)
CONFIGS = [
    (1, "v1", "cpu"),
    (1, "v2", "cpu"),
    (2, "v1", "cpu"),
    (2, "v2", "cpu"),
    (1, "v2", "gpu"),
    (2, "v2", "gpu"),
]


# Сервис на n ядрах: по одному процессу uvicorn на ядро; для GPU нейросеть считается на видеокарте
def start_server(n_cpus, device):
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    if device == "gpu":
        env["NN_BACKEND"] = "torch-cuda"
    cores = ",".join(str(i) for i in range(n_cpus))
    cmd = [
        "taskset",
        "-c",
        cores,
        sys.executable,
        "-m",
        "uvicorn",
        "src.api.app:app",
        "--port",
        "8000",
        "--workers",
        str(n_cpus),
        "--log-level",
        "warning",
    ]
    server = subprocess.Popen(cmd, cwd=ROOT, env=env)
    for _ in range(60):
        try:
            if requests.get(HOST, timeout=1).ok:
                return server
        except requests.ConnectionError:
            pass
        time.sleep(0.5)
    server.kill()
    raise RuntimeError("Сервис не запустился")


# Прогрев: каждый процесс загружает модели при первом запросе
def warm_up():
    for _ in range(30):
        requests.post(f"{HOST}/predict", json=EXAMPLE, timeout=30)
        requests.post(f"{HOST}/v2/predict", json=EXAMPLE, timeout=30)


def run_locust(version, prefix):
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    cmd = [
        "taskset",
        "-c",
        LOCUST_CORES,
        sys.executable,
        "-m",
        "locust",
        "-f",
        "tests/load/locustfile.py",
        "--headless",
        "-u",
        str(USERS),
        "-r",
        str(SPAWN_RATE),
        "-t",
        DURATION,
        "--host",
        HOST,
        "--tags",
        version,
        "--csv",
        str(prefix),
        "--html",
        f"{prefix}.html",
        "--only-summary",
        "--processes",
        "4",
    ]
    subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, check=False)
    stats = pd.read_csv(f"{prefix}_stats.csv")
    return stats[stats["Name"] == "Aggregated"].iloc[0]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for n_cpus, version, device in CONFIGS:
        print(f"Тест: {n_cpus} CPU, {device}, модель {version} ...", flush=True)
        server = start_server(n_cpus, device)
        try:
            warm_up()
            s = run_locust(version, OUT_DIR / f"{version}_{n_cpus}cpu_{device}")
        finally:
            server.terminate()
            server.wait(timeout=10)
        rows.append(
            {
                "cpus": n_cpus,
                "device": device,
                "model": version,
                "requests": int(s["Request Count"]),
                "failures": int(s["Failure Count"]),
                "rps": round(float(s["Requests/s"]), 1),
                "median_ms": round(float(s["50%"])),
                "p95_ms": round(float(s["95%"])),
                "p99_ms": round(float(s["99%"])),
            }
        )
    report = pd.DataFrame(rows)
    report.to_csv(REPORT_PATH, index=False)
    print()
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
