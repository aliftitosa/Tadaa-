"""Export one trained PyTorch model to Core ML (iOS) and LiteRT .tflite (Android), then check parity.

    from export_model import Deployable, export
    net = MyFaceParser(); net.load_state_dict(torch.load("best.pt"))
    export(Deployable(net, softmax=True), name="FaceParsing", tflite_name="face_parsing",
           input_shape=(1, 3, 256, 256), output_names=["probs"],
           out_dir=Path("ml/models/face_parsing/export"))

Contract (see ml/models/README.md): input is RGB float32 in [0, 1], NCHW, named `image`.
Normalisation (and softmax, when the model card says so) live inside the exported graph.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


class Deployable(torch.nn.Module):
    """Wraps a trained net so the exported graph takes [0, 1] RGB and (optionally) returns probabilities."""

    def __init__(self, net: torch.nn.Module, mean=IMAGENET_MEAN, std=IMAGENET_STD, softmax: bool = False):
        super().__init__()
        self.net = net
        self.register_buffer("mean", torch.tensor(mean).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor(std).view(1, 3, 1, 1))
        self.softmax = softmax

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        out = self.net((image - self.mean) / self.std)
        return torch.softmax(out, dim=1) if self.softmax else out


def export(model: torch.nn.Module, name: str, tflite_name: str, input_shape: tuple[int, ...],
           output_names: list[str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    model = model.eval()
    example = torch.rand(*input_shape)
    with torch.no_grad():
        reference = model(example).numpy()

    # iOS: Core ML ML Program, FP16 weights.
    import coremltools as ct
    traced = torch.jit.trace(model, example)
    mlmodel = ct.convert(
        traced,
        inputs=[ct.TensorType(name="image", shape=input_shape)],
        outputs=[ct.TensorType(name=n) for n in output_names],
        convert_to="mlprogram",
        compute_precision=ct.precision.FLOAT16,
        minimum_deployment_target=ct.target.iOS17,
    )
    mlmodel.save(str(out_dir / f"{name}.mlpackage"))
    print(f"saved {name}.mlpackage")

    # Android: LiteRT .tflite via litert-torch (pip install litert-torch).
    import litert_torch
    edge = litert_torch.convert(model, (example,))
    edge.export(str(out_dir / f"{tflite_name}.tflite"))
    print(f"saved {tflite_name}.tflite")

    # Parity: both runtimes against PyTorch on the same random input.
    tfl = np.asarray(edge(example))
    print(f"tflite  max |diff| = {np.abs(tfl - reference).max():.5f}")
    try:  # Core ML prediction only runs on macOS.
        cm = next(iter(mlmodel.predict({"image": example.numpy()}).values()))
        print(f"coreml  max |diff| = {np.abs(cm - reference).max():.5f}  (FP16, expect ~1e-2)")
    except Exception as error:  # noqa: BLE001
        print(f"coreml parity skipped: {error}")
