"""Cross-check the projection against the boxes computed earlier inside Blender.

Both use the historical poses (``photos.json``), so any gap comes from the method.
"""

import json
from pathlib import Path

import numpy as np

from training.build_dataset import annotate, load_defects, load_scene

ROOT = Path(__file__).resolve().parents[2]


def iou(a, b) -> float:
    """Intersection over union of two pixel boxes."""
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    inter = max(0, width) * max(0, height)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union


def main() -> None:
    folder = ROOT / "ai_evaluation/blender"
    photos = json.loads((folder / "photos.json").read_text())
    truth = {
        p["photo"]: p["gt"] for p in json.loads((folder / "gt_boxes.json").read_text())
    }
    defects = load_defects(folder / "defects_world.json")
    scene = load_scene(
        ROOT / "Autonomous-Drone-Inspection/gazebo_simulation/worlds/environments"
        "/residence_saada.glb"
    )
    both = only_old = only_new = 0
    ious = []
    for photo in photos["photos"]:
        point = {
            "camera_world_position": photo["cam_world"],
            "camera_world_orientation_xyzw": photo["q"],
        }
        new = {
            b["instance"]: b["bbox"]
            for b in annotate(point, defects, scene, photos)
            if b["labelled"]
        }
        old = {
            b["instance"]: b["bbox"]
            for b in truth[photo["photo"]]
            if b["visible_fraction"] >= 0.5
        }
        both += len(new.keys() & old.keys())
        only_old += len(old.keys() - new.keys())
        only_new += len(new.keys() - old.keys())
        ious += [iou(new[k], old[k]) for k in new.keys() & old.keys()]
    result = {
        "boxes_in_both": both,
        "only_blender": only_old,
        "only_projection": only_new,
        "median_iou": round(float(np.median(ious)), 4),
        "min_iou": round(float(np.min(ious)), 4),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
