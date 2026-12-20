"""Measure a YOLO detector on a split of the Saada dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def f1_score(precision: float, recall: float) -> float:
    """Harmonic mean of precision and recall (0 when both are 0)."""
    total = precision + recall
    return 2 * precision * recall / total if total else 0.0


def evaluate(weights, data: Path, split: str, out: Path, imgsz: int = 640) -> dict:
    """Run the Ultralytics validation and return global and per-class metrics."""
    from ultralytics import YOLO

    result = YOLO(str(weights)).val(
        data=str(data),
        split=split,
        imgsz=imgsz,
        batch=16,
        conf=0.001,
        iou=0.6,
        workers=4,
        plots=True,
        verbose=False,
        project=str(out.resolve().parent),
        name=out.name,
        exist_ok=True,
    )
    box = result.box
    metrics = {
        "precision": float(box.mp),
        "recall": float(box.mr),
        "f1": f1_score(float(box.mp), float(box.mr)),
        "map50": float(box.map50),
        "map50_95": float(box.map),
        "inference_ms": float(result.speed["inference"]),
        "per_class": {},
    }
    for position, class_id in enumerate(box.ap_class_index):
        precision, recall = float(box.p[position]), float(box.r[position])
        metrics["per_class"][result.names[int(class_id)]] = {
            "precision": precision,
            "recall": recall,
            "f1": f1_score(precision, recall),
            "map50": float(box.ap50[position]),
            "map50_95": float(box.ap[position]),
        }
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--split", default="test", choices=["val", "test"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    metrics = evaluate(args.weights, args.data, args.split, args.out)
    (args.out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
