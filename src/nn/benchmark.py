# Замеры скорости инференса(PyTorch, TorchScript и ONNX Runtime, CPU и GPU, разный размер запроса)

import os
import platform
import time
import warnings
import numpy as np
import onnxruntime as ort
import pandas as pd
import torch
from sklearn.metrics import roc_auc_score
from src.config import ROOT
from src.nn.artifacts import ONNX_INT8_PATH, ONNX_PATH, load_test_features, load_torch_model

REPORT_PATH = ROOT / "reports" / "nn_benchmark.csv"
N_RUNS = {1: 500, 64: 200, 1024: 50}  # число повторов для каждого размера запроса
WARMUP = 20  # прогревочные запуски, в замеры не входят
N_THREADS = os.cpu_count()


def torch_runner(device):
    model = load_torch_model().to(device)

    def predict(X):
        with torch.no_grad():
            proba = torch.sigmoid(model(torch.from_numpy(X).to(device)))
        return proba.cpu().numpy()

    return predict


# TorchScript(модель записана трассировкой и «заморожена» для инференса)
def torchscript_runner():
    model = load_torch_model()
    example = torch.zeros(1, model.net[0].in_features)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        scripted = torch.jit.freeze(torch.jit.trace(model, example))

    def predict(X):
        with torch.no_grad():
            return torch.sigmoid(scripted(torch.from_numpy(X))).numpy()

    return predict


def onnx_runner(path, provider="CPUExecutionProvider"):
    options = ort.SessionOptions()
    options.intra_op_num_threads = N_THREADS
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    session = ort.InferenceSession(str(path), options, providers=[provider])
    return lambda X: session.run(["pd"], {"features": X})[0]


# Время одного вызова в мс. для каждого повтора
def measure(predict, X, n_runs):
    for _ in range(WARMUP):
        predict(X)
    times = []
    for _ in range(n_runs):
        start = time.perf_counter()
        predict(X)
        times.append((time.perf_counter() - start) * 1000)
    return np.array(times)


def cpu_name():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def main():
    torch.set_num_threads(N_THREADS)
    X, y = load_test_features()

    engines = {
        "PyTorch CPU": torch_runner("cpu"),
        "TorchScript CPU": torchscript_runner(),
        "ONNX CPU fp32": onnx_runner(ONNX_PATH),
        "ONNX CPU int8": onnx_runner(ONNX_INT8_PATH),
    }
    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    if gpu:
        engines["PyTorch GPU"] = torch_runner("cuda")
    if "CUDAExecutionProvider" in ort.get_available_providers():
        engines["ONNX GPU fp32"] = onnx_runner(ONNX_PATH, "CUDAExecutionProvider")

    print(f"CPU: {cpu_name()}, потоков: {N_THREADS}")
    print(f"GPU: {gpu or 'нет'}")
    print(f"ONNX Runtime providers: {ort.get_available_providers()}\n")

    rows = []
    for engine, predict in engines.items():
        auc = roc_auc_score(y, predict(X))
        for batch, n_runs in N_RUNS.items():
            times = measure(predict, X[:batch], n_runs)
            median = float(np.median(times))
            rows.append(
                {
                    "engine": engine,
                    "batch": batch,
                    "latency_median_ms": round(median, 3),
                    "latency_p95_ms": round(float(np.percentile(times, 95)), 3),
                    "throughput_rows_per_s": round(batch / median * 1000),
                    "test_roc_auc": round(auc, 4),
                }
            )
        print(f"  {engine}: готово", flush=True)

    report = pd.DataFrame(rows)
    report.to_csv(REPORT_PATH, index=False)
    print()
    print(report.to_string(index=False))


if __name__ == "__main__":
    main()
