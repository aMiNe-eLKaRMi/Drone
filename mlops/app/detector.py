"""YOLO11 detector served with OpenVINO."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from queue import Queue
from time import perf_counter

import cv2
import numpy as np
from PIL import Image

PADDING = 114


@dataclass
class Detection:
    class_id: int
    label: str
    confidence: float
    box: list[float]


def letterbox(image: Image.Image, size: tuple[int, int]):
    """Resize without distortion and pad to the (height, width) of the model."""
    target_height, target_width = size
    scale = min(target_width / image.width, target_height / image.height)
    width, height = round(image.width * scale), round(image.height * scale)
    left = round((target_width - width) / 2 - 0.1)
    top = round((target_height - height) / 2 - 0.1)
    canvas = np.full((target_height, target_width, 3), PADDING, dtype=np.uint8)
    # OpenCV, like Ultralytics: the Pillow filter changes 8 % of the detections.
    resized = cv2.resize(
        np.asarray(image), (width, height), interpolation=cv2.INTER_LINEAR
    )
    canvas[top : top + height, left : left + width] = resized
    tensor = canvas.transpose(2, 0, 1)[None].astype(np.float32) / 255
    return tensor, scale, left, top


class Detector:
    """One ONNX model, several parallel requests: each call holds one to predict."""

    def __init__(self, folder: Path, sessions: int = 1, threads: int = 1):
        import openvino

        self.info = json.loads((folder / "model_info.json").read_text())
        self.classes = self.info["classes"]
        self.size = tuple(self.info["input_size"])
        sessions = max(1, sessions)
        # OpenVINO runs the same ONNX file about 60 % faster than ONNX Runtime on CPU.
        compiled = openvino.Core().compile_model(
            str(folder / "model.onnx"),
            "CPU",
            {
                "NUM_STREAMS": sessions,
                "INFERENCE_NUM_THREADS": sessions * threads,
                # Full precision: the detections validated in MLflow must not change.
                "INFERENCE_PRECISION_HINT": "f32",
            },
        )
        self.pool: Queue = Queue()
        blank = np.zeros((1, 3, *self.size), dtype=np.float32)
        for _ in range(sessions):
            request = compiled.create_infer_request()
            # The first run is four times slower: done here, not on a user request.
            request.infer({0: blank})
            self.pool.put(request)

    def predict(self, image: Image.Image, confidence: float):
        """Return the detections (pixels of the input image) and the model time."""
        tensor, scale, left, top = letterbox(image, self.size)
        request = self.pool.get()
        try:
            started = perf_counter()
            request.infer({0: tensor})
            # Copied: the next request reuses this memory.
            output = request.get_output_tensor(0).data[0].copy()
            elapsed = perf_counter() - started
        finally:
            self.pool.put(request)
        detections = []
        for x0, y0, x1, y1, score, class_id in output:
            if score < confidence:
                continue
            xs = np.clip((np.array([x0, x1]) - left) / scale, 0, image.width)
            ys = np.clip((np.array([y0, y1]) - top) / scale, 0, image.height)
            box = [round(float(v), 1) for v in (xs[0], ys[0], xs[1], ys[1])]
            index = int(class_id)
            detections.append(
                Detection(index, self.classes[index], round(float(score), 4), box)
            )
        return detections, elapsed
