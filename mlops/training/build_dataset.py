"""Rebuild the YOLO dataset of Résidence Saada from versioned ground truth.

The boxes are never drawn by hand nor predicted by a model. Each defect polygon of
the Blender scene (``defects_world.json``) is projected into a flight photo with the
camera pose recorded during the flight. Visibility is measured by ray casting against
the 3D model used by the simulator, so a defect hidden by a balcony is not labelled.

Buildings are never shared between splits: train B01-B08, val B09-B10, test B11-B16.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
from collections import Counter
from pathlib import Path

import numpy as np

CLASSES = ["crack", "leakage", "abscission", "corrosion", "bulge"]
MATERIAL_CLASS = {
    "Fissure": "crack",
    "Humidite": "leakage",
    "Terre": "abscission",
    "Rouille": "corrosion",
    "Enduit": "bulge",
}
MAX_DISTANCE_M = 25.0
MIN_BOX_PX = 6
MIN_VISIBLE = 0.5
AMBIGUOUS_VISIBLE = 0.15
MAX_SAMPLES = 48
HIT_TOLERANCE_M = 0.06


def split_of(building: str) -> str:
    """Return the split of a building; a building belongs to one split only."""
    number = int(building[1:])
    if number <= 8:
        return "train"
    return "val" if number <= 10 else "test"


def class_of(materials: dict) -> int:
    """Map the Blender material of a defect to its class index."""
    material = max(materials, key=materials.get)
    return CLASSES.index(MATERIAL_CLASS[material.split("_")[0]])


def rotation_matrix(quaternion_xyzw) -> np.ndarray:
    """Camera-to-world rotation matrix of a unit quaternion."""
    x, y, z, w = np.asarray(quaternion_xyzw, float) / np.linalg.norm(quaternion_xyzw)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def project(points: np.ndarray, position, rotation, camera: dict) -> np.ndarray:
    """Project world points; rows are (u, v, depth), NaN behind the camera."""
    local = (points - np.asarray(position)) @ rotation
    depth = np.where(local[:, 2] > 0.05, local[:, 2], np.nan)
    u = camera["fx"] * local[:, 0] / depth + camera["cx"]
    v = camera["fy"] * local[:, 1] / depth + camera["cy"]
    return np.column_stack([u, v, depth])


def yolo_line(class_id: int, box, width: int, height: int) -> str:
    """Format a pixel box as a normalised YOLO label line."""
    x0, y0, x1, y1 = box
    return (
        f"{class_id} {(x0 + x1) / 2 / width:.6f} {(y0 + y1) / 2 / height:.6f} "
        f"{(x1 - x0) / width:.6f} {(y1 - y0) / height:.6f}"
    )


def load_defects(path: Path) -> list[dict]:
    """Load the defect polygons with deterministic visibility samples."""
    rng = random.Random(42)
    defects = []
    for key, item in json.loads(path.read_text())["instances"].items():
        polygons = [np.asarray(p, float) for p in item["tris"]]
        centres = [p.mean(axis=0) for p in polygons]
        if len(centres) > MAX_SAMPLES:
            centres = rng.sample(centres, MAX_SAMPLES)
        vertices = np.vstack(polygons)
        defects.append(
            {
                "id": int(key),
                "class_id": class_of(item["materials"]),
                "samples": np.asarray(centres),
                "vertices": vertices,
                "centre": vertices.mean(axis=0),
            }
        )
    return defects


def node_matrix(node: dict) -> np.ndarray:
    """Local transform of a glTF node."""
    if "matrix" in node:
        return np.asarray(node["matrix"], float).reshape(4, 4).T
    matrix = np.eye(4)
    rotation = rotation_matrix(node.get("rotation", [0, 0, 0, 1]))
    matrix[:3, :3] = rotation * np.asarray(node.get("scale", [1, 1, 1]), float)
    matrix[:3, 3] = node.get("translation", [0, 0, 0])
    return matrix


def read_glb_geometry(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Read positions and triangles only.

    Generic loaders decode the 562 textures of the model and need more than 20 GB.
    """
    data = np.memmap(path, dtype=np.uint8, mode="r")
    json_length = int(data[12:16].view("<u4")[0])
    gltf = json.loads(bytes(data[20 : 20 + json_length]))
    binary = data[28 + json_length :]

    def accessor(index: int) -> np.ndarray:
        item = gltf["accessors"][index]
        view = gltf["bufferViews"][item["bufferView"]]
        dtype = np.dtype(
            {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[item["componentType"]]
        )
        size = {"SCALAR": 1, "VEC3": 3}[item["type"]]
        stride = view.get("byteStride", dtype.itemsize * size)
        start = view.get("byteOffset", 0) + item.get("byteOffset", 0)
        count = item["count"]
        raw = np.array(
            binary[start : start + stride * (count - 1) + dtype.itemsize * size]
        )
        return np.ndarray((count, size), dtype, raw, strides=(stride, dtype.itemsize))

    vertices, faces, offset = [], [], 0
    scene = gltf["scenes"][gltf.get("scene", 0)]
    stack = [(index, np.eye(4)) for index in scene["nodes"]]
    while stack:
        index, parent = stack.pop()
        node = gltf["nodes"][index]
        world = parent @ node_matrix(node)
        stack.extend((child, world) for child in node.get("children", []))
        if "mesh" not in node:
            continue
        for primitive in gltf["meshes"][node["mesh"]]["primitives"]:
            if primitive.get("mode", 4) != 4:
                continue
            points = accessor(primitive["attributes"]["POSITION"]).astype(float)
            triangles = accessor(primitive["indices"]).astype(np.int64).reshape(-1, 3)
            vertices.append(points @ world[:3, :3].T + world[:3, 3])
            faces.append(triangles + offset)
            offset += len(points)
    return np.vstack(vertices), np.vstack(faces)


def load_scene(path: Path):
    """Load the simulator model in the odom frame (glTF is Y-up, odom is Z-up)."""
    import trimesh

    vertices, faces = read_glb_geometry(path)
    x, y, z = vertices.T
    return trimesh.Trimesh(
        vertices=np.column_stack([x, -z, y]), faces=faces, process=False
    )


def visible_fraction(scene, position, samples: np.ndarray, inside) -> float:
    """Share of the samples in the image and not hidden by the scene."""
    if not inside.any():
        return 0.0
    targets = samples[inside]
    direction = targets - position
    distance = np.linalg.norm(direction, axis=1)
    direction /= distance[:, None]
    origins = np.repeat(np.asarray(position)[None], len(targets), axis=0)
    hits, rays, _ = scene.ray.intersects_location(
        origins, direction, multiple_hits=False
    )
    reached = np.linalg.norm(hits - targets[rays], axis=1) < HIT_TOLERANCE_M
    return float(reached.sum() / len(samples))


def annotate(point: dict, defects: list[dict], scene, camera: dict) -> list[dict]:
    """Return labelled and ambiguous boxes of a photo."""
    width, height = camera["width"], camera["height"]
    position = np.asarray(point["camera_world_position"], float)
    rotation = rotation_matrix(point["camera_world_orientation_xyzw"])
    boxes = []
    for defect in defects:
        if np.linalg.norm(defect["centre"] - position) > MAX_DISTANCE_M:
            continue
        uv = project(defect["samples"], position, rotation, camera)
        inside = (
            (uv[:, 0] >= 0) & (uv[:, 0] < width) & (uv[:, 1] >= 0) & (uv[:, 1] < height)
        )
        fraction = visible_fraction(scene, position, defect["samples"], inside)
        if fraction < AMBIGUOUS_VISIBLE:
            continue
        corners = project(defect["vertices"], position, rotation, camera)
        x0, y0 = np.nanmin(corners[:, :2], axis=0).clip(0)
        x1 = min(width - 1, np.nanmax(corners[:, 0]))
        y1 = min(height - 1, np.nanmax(corners[:, 1]))
        if x1 - x0 < MIN_BOX_PX or y1 - y0 < MIN_BOX_PX:
            continue
        boxes.append(
            {
                "instance": defect["id"],
                "class_id": defect["class_id"],
                "bbox": [round(float(v), 1) for v in (x0, y0, x1, y1)],
                "visible_fraction": round(fraction, 3),
                "labelled": fraction >= MIN_VISIBLE,
            }
        )
    return boxes


def dataset_version(records: list[dict]) -> str:
    """Content hash of images and labels: same data, same version."""
    digest = hashlib.sha256()
    for record in sorted(records, key=lambda r: r["point"]):
        digest.update(record["image_sha256"].encode())
        digest.update("\n".join(record["labels"]).encode())
    return digest.hexdigest()[:12]


def build(args) -> dict:
    """Write images, labels, data.yaml and manifest.json; return the manifest."""
    points = json.loads((args.reference / "inventory.json").read_text())["points"]
    photos = json.loads((args.ground_truth / "photos.json").read_text())
    camera = {k: photos[k] for k in ("fx", "fy", "cx", "cy", "width", "height")}
    defects = load_defects(args.ground_truth / "defects_world.json")
    scene = load_scene(args.scene)
    names = sorted(points)[:: args.every]
    records, counts, ambiguous = [], {}, 0
    for name in names:
        point = points[name]
        split = split_of(point["building"])
        boxes = annotate(point, defects, scene, camera)
        kept = [b for b in boxes if b["labelled"]]
        ambiguous += len(boxes) - len(kept)
        labels = [
            yolo_line(b["class_id"], b["bbox"], camera["width"], camera["height"])
            for b in kept
        ]
        source = args.reference / "images" / f"{name}.jpg"
        sha = hashlib.sha256(source.read_bytes()).hexdigest()
        if sha != point["sha256"]:
            raise ValueError(f"{name}: the photo differs from the flight inventory")
        for kind in ("images", "labels"):
            (args.output / kind / split).mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, args.output / "images" / split / f"{name}.jpg")
        label_file = args.output / "labels" / split / f"{name}.txt"
        label_file.write_text("\n".join(labels) + ("\n" if labels else ""))
        bucket = counts.setdefault(split, {"images": 0, "boxes": Counter()})
        bucket["images"] += 1
        bucket["boxes"].update(CLASSES[b["class_id"]] for b in kept)
        records.append(
            {
                "point": name,
                "split": split,
                "image_sha256": sha,
                "labels": labels,
                "boxes": boxes,
            }
        )
    manifest = {
        "version": dataset_version(records),
        "source": "Saada simulation photos, boxes projected from the Blender scene",
        "classes": CLASSES,
        "splits": counts,
        "ambiguous_boxes_not_labelled": ambiguous,
        "every": args.every,
        "records": records,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest))
    names_yaml = "".join(f"  {i}: {c}\n" for i, c in enumerate(CLASSES))
    (args.output / "data.yaml").write_text(
        f"path: {args.output.resolve()}\ntrain: images/train\nval: images/val\n"
        f"test: images/test\nnames:\n{names_yaml}"
    )
    return manifest


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    simulator = root / "Autonomous-Drone-Inspection"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reference", type=Path, default=simulator / "data/reference_defects"
    )
    parser.add_argument(
        "--ground-truth", type=Path, default=root / "ai_evaluation/blender"
    )
    parser.add_argument(
        "--scene",
        type=Path,
        default=simulator / "gazebo_simulation/worlds/environments/residence_saada.glb",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--every", type=int, default=1, help="keep one photo out of N")
    args = parser.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        parser.error(f"{args.output} is not empty; choose a new folder")
    manifest = build(args)
    summary = {k: v for k, v in manifest.items() if k != "records"}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
