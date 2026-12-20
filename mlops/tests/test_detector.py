"""Geometry of the pre- and post-processing, without any ONNX file."""

from queue import Queue
from types import SimpleNamespace

import numpy as np
from PIL import Image

from app.detector import Detector, letterbox


def test_letterbox_keeps_ratio():
    tensor, scale, left, top = letterbox(
        Image.new("RGB", (1280, 720), "white"), (384, 640)
    )
    assert tensor.shape == (1, 3, 384, 640)
    assert (scale, left, top) == (0.5, 0, 12)
    assert tensor[0, 0, 0, 0] == np.float32(114 / 255)
    assert tensor[0, 0, 192, 320] == 1


def test_boxes_return_to_image_pixels():
    rows = np.array(
        [[50, 62, 100, 112, 0.8, 1], [0, 0, 640, 384, 0.6, 0], [0, 0, 9, 9, 0.1, 0]]
    )
    session = SimpleNamespace(
        infer=lambda feed: None,
        get_output_tensor=lambda index: SimpleNamespace(data=rows[None]),
    )
    detector = Detector.__new__(Detector)
    detector.classes, detector.size, detector.pool = (
        ["crack", "leakage"],
        (384, 640),
        Queue(),
    )
    detector.pool.put(session)
    found, elapsed = detector.predict(Image.new("RGB", (1280, 720)), 0.25)
    assert [d.label for d in found] == ["leakage", "crack"]
    assert found[0].box == [100.0, 100.0, 200.0, 200.0]
    assert found[1].box == [0.0, 0.0, 1280.0, 720.0]
    assert elapsed >= 0
    assert detector.pool.qsize() == 1
