"""Export the champion to ONNX, with the metadata the inference service reports."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from mlflow.tracking import MlflowClient

from training.registry import champion_version, fetch_weights, load_config, sha256


def check_parity(model, folder: Path, photos: Path, size: list[int]) -> dict:
    """Compare the served ONNX model with the validated PyTorch weights."""
    from PIL import Image

    from app.detector import Detector

    detector = Detector(folder, 1, 4)
    expected = found = extra = 0
    for path in sorted(photos.glob("B1[1-6]*.jpg"))[::2]:
        image = Image.open(path).convert("RGB")
        served, _ = detector.predict(image, 0.25)
        boxes = model.predict(image, conf=0.25, iou=0.6, imgsz=size, verbose=False)[0]
        matched = 0
        for class_id, box in zip(boxes.boxes.cls.tolist(), boxes.boxes.xyxy.tolist()):
            expected += 1
            matched += any(
                item.class_id == int(class_id)
                and max(abs(a - b) for a, b in zip(item.box, box)) < 8
                for item in served
            )
        found += matched
        extra += len(served) - matched
    result = {"pytorch_detections": expected, "found_by_onnx": found, "extra": extra}
    if not expected or found < 0.98 * expected or extra > 0.02 * expected:
        raise SystemExit(f"The exported model differs from the validated one: {result}")
    return result


def export(out: Path, photos: Path) -> dict:
    """Write model.onnx and model_info.json; return the metadata."""
    from ultralytics import YOLO

    config = load_config()
    client = MlflowClient()
    version = champion_version(client, config["registered_model"])
    if version is None:
        raise SystemExit("No champion in the registry: nothing can be deployed")
    out.mkdir(parents=True, exist_ok=True)
    weights = fetch_weights(client, version, out / "weights")
    model = YOLO(str(weights))
    exported = model.export(
        format="onnx",
        imgsz=config["export_size"],
        nms=True,
        conf=0.05,
        iou=0.6,
        device="cpu",
        simplify=False,
    )
    shutil.move(exported, out / "model.onnx")
    metrics = client.get_run(version.run_id).data.metrics
    info = {
        "name": config["registered_model"],
        "version": version.version,
        "run_id": version.run_id,
        "dataset_version": version.tags.get("dataset", "unknown"),
        "weights_sha256": version.tags["sha256"],
        "onnx_sha256": sha256(out / "model.onnx"),
        "input_size": config["export_size"],
        "classes": [model.names[i] for i in sorted(model.names)],
        "test_metrics": {
            name: round(metrics[f"test/{name}"], 4)
            for name in ("precision", "recall", "f1", "map50", "map50_95")
        },
        "scope": "Measured on simulated photos only (Saada, buildings B11-B16)",
    }
    path = out / "model_info.json"
    path.write_text(json.dumps(info, indent=2))
    info["parity"] = check_parity(model, out, photos, config["export_size"])
    path.write_text(json.dumps(info, indent=2))
    shutil.rmtree(out / "weights")
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--photos", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(export(args.out, args.photos), indent=2))


if __name__ == "__main__":
    main()
