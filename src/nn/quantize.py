# Статическая квантизация ONNX-модели: float32 -> int8


import json
import joblib
import numpy as np
import pandas as pd
from onnxruntime.quantization import (
    CalibrationDataReader,
    QuantFormat,
    QuantType,
    quantize_static,
)
from onnxruntime.quantization.shape_inference import quant_pre_process
from sklearn.metrics import roc_auc_score
from src.config import RANDOM_STATE, ROOT, TARGET, TRAIN_PATH
from src.nn.artifacts import NN_METRICS_PATH, ONNX_INT8_PATH, ONNX_PATH, load_test_features
from src.nn.train_nn import PREPROCESSOR_PATH, to_array
from src.nn.validate_onnx import onnx_predict

# Клиентов из train для калибровки
N_CALIBRATION = 1000
PREPARED_PATH = ROOT / "models" / "nn_model_prep.onnx"


# Подаёт квантизатору клиентов по одному
class TrainSampleReader(CalibrationDataReader):
    def __init__(self, X):
        self.rows = iter([{"features": row[None, :]} for row in X])

    def get_next(self):
        return next(self.rows, None)


def calibration_sample():
    prep = joblib.load(PREPROCESSOR_PATH)
    train = pd.read_csv(TRAIN_PATH).sample(N_CALIBRATION, random_state=RANDOM_STATE)
    return to_array(prep.transform(train.drop(columns=[TARGET])))


def main():
    quant_pre_process(str(ONNX_PATH), str(PREPARED_PATH))
    quantize_static(
        str(PREPARED_PATH),
        str(ONNX_INT8_PATH),
        TrainSampleReader(calibration_sample()),
        quant_format=QuantFormat.QDQ,
        weight_type=QuantType.QInt8,
        activation_type=QuantType.QInt8,
        per_channel=True,
    )
    PREPARED_PATH.unlink()

    X, y = load_test_features()
    with open(NN_METRICS_PATH, encoding="utf-8") as f:
        threshold = json.load(f)["threshold"]
    p32, p8 = onnx_predict(ONNX_PATH, X), onnx_predict(ONNX_INT8_PATH, X)

    size32 = ONNX_PATH.stat().st_size / 1024
    size8 = ONNX_INT8_PATH.stat().st_size / 1024
    print(
        f"Размер файла:       {size32:.1f} КБ -> {size8:.1f} КБ (в {size32 / size8:.1f} раза меньше)"
    )
    print(f"ROC-AUC на test:    {roc_auc_score(y, p32):.4f} -> {roc_auc_score(y, p8):.4f}")
    print(f"Макс. отличие PD:   {np.abs(p32 - p8).max():.4f}")
    print(f"Среднее отличие PD: {np.abs(p32 - p8).mean():.4f}")
    same = ((p32 >= threshold) == (p8 >= threshold)).mean()
    print(f"Совпадение классов: {same:.2%}")


if __name__ == "__main__":
    main()
