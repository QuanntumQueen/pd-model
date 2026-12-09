# Конвертация нейросети в ONNX

import onnx
import torch
from torch import nn
from src.nn.artifacts import ONNX_PATH, load_torch_model


# Сеть + сигмоида: ONNX-модель сразу выдаёт вероятность дефолта
class ProbaModel(nn.Module):
    def __init__(self, net):
        super().__init__()
        self.net = net

    def forward(self, x):
        return torch.sigmoid(self.net(x))


def main():
    net = load_torch_model()
    model = ProbaModel(net).eval()
    n_features = net.net[0].in_features
    dummy = torch.zeros(4, n_features)  # пример входа: 4 клиента по n_features признаков

    torch.onnx.export(
        model,
        (dummy,),
        str(ONNX_PATH),
        input_names=["features"],
        output_names=["pd"],
        dynamic_shapes=({0: torch.export.Dim("batch")},),
        external_data=False,
        verbose=False,
    )

    onnx_model = onnx.load(str(ONNX_PATH))
    onnx.checker.check_model(onnx_model)
    size_kb = ONNX_PATH.stat().st_size / 1024
    print(f"Сохранено: {ONNX_PATH.name}, {size_kb:.1f} КБ")
    print("Opset:", onnx_model.opset_import[0].version)
    print("Вход: ", onnx_model.graph.input[0].name, "| выход:", onnx_model.graph.output[0].name)
    print("Операторы графа:", sorted({node.op_type for node in onnx_model.graph.node}))


if __name__ == "__main__":
    main()
