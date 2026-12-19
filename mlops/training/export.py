"""Export the champion to ONNX, with the metadata the inference service reports."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from mlflow.tracking import MlflowClient

from training.registry import champion_version, fetch_weights, load_config, sha256


def export(out: Path) -> dict:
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
    shutil.rmtree(out / "weights")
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
    (out / "model_info.json").write_text(json.dumps(info, indent=2))
    return info


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    print(json.dumps(export(parser.parse_args().out), indent=2))


if __name__ == "__main__":
    main()
