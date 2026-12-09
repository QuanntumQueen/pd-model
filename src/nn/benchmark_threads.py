# Как скорость инференса зависит от числа ядер CPU (имитация инстансов разного размера)

import numpy as np
import pandas as pd
import torch
from src.config import ROOT
from src.nn.artifacts import ONNX_INT8_PATH, ONNX_PATH, load_test_features
from src.nn.benchmark import measure, onnx_runner, torch_runner
import src.nn.benchmark as bench

REPORT_PATH = ROOT / "reports" / "nn_benchmark_threads.csv"
THREADS = [1, 2, 4, 8]
BATCHES = {1: 500, 1024: 50}


def main():
    X, _ = load_test_features()
    rows = []
    for n in THREADS:
        torch.set_num_threads(n)
        bench.N_THREADS = n  # onnx_runner берёт число потоков отсюда
        engines = {
            "PyTorch CPU": torch_runner("cpu"),
            "ONNX CPU fp32": onnx_runner(ONNX_PATH),
            "ONNX CPU int8": onnx_runner(ONNX_INT8_PATH),
        }
        for engine, predict in engines.items():
            for batch, n_runs in BATCHES.items():
                median = float(np.median(measure(predict, X[:batch], n_runs)))
                rows.append(
                    {
                        "threads": n,
                        "engine": engine,
                        "batch": batch,
                        "latency_median_ms": round(median, 3),
                        "throughput_rows_per_s": round(batch / median * 1000),
                    }
                )
        print(f"  потоков {n}: готово", flush=True)

    report = pd.DataFrame(rows)
    report.to_csv(REPORT_PATH, index=False)
    table = report.pivot_table(
        index=["engine", "batch"], columns="threads", values="latency_median_ms"
    )
    print("\nМедиана задержки, мс (столбцы: число потоков)")
    print(table.to_string())


if __name__ == "__main__":
    main()
