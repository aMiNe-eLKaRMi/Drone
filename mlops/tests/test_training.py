"""Rules of the dataset, the promotion gate and the registry."""

import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from training import build_dataset as dataset
from training import gate
from training.registry import load_config

RULES = {
    "floors": {"f1": 0.67, "map50": 0.65},
    "not_below_champion": ["map50", "f1"],
    "max_class_map50_drop": 0.10,
}


def metrics(f1=0.75, map50=0.72, crack=0.9):
    return {"f1": f1, "map50": map50, "per_class": {"crack": {"map50": crack}}}


def test_better_model_is_promoted():
    decision = gate.decide(metrics(0.8, 0.8), metrics(), RULES)
    assert decision == {"promote": True, "reasons": []}


def test_first_model_only_needs_the_floors():
    assert gate.decide(metrics(), None, RULES)["promote"]


def test_low_f1_is_refused():
    decision = gate.decide(metrics(f1=0.2), None, RULES)
    assert not decision["promote"]
    assert "f1" in decision["reasons"][0]


def test_worse_than_champion_is_refused():
    assert not gate.decide(metrics(0.70, 0.70), metrics(), RULES)["promote"]


def test_lost_class_is_refused():
    decision = gate.decide(metrics(0.8, 0.8, crack=0.5), metrics(), RULES)
    assert "class crack" in decision["reasons"][0]


def test_best_candidate_uses_validation():
    low = {"name": "a", "val": {"map50_95": 0.3, "f1": 0.9}}
    high = {"name": "b", "val": {"map50_95": 0.4, "f1": 0.5}}
    assert gate.select_best([low, high])["name"] == "b"
    with pytest.raises(ValueError):
        gate.select_best([])


def test_buildings_are_never_shared():
    splits = [dataset.split_of(f"B{i:02d}") for i in range(1, 17)]
    assert splits == ["train"] * 8 + ["val"] * 2 + ["test"] * 6


def test_material_to_class():
    assert dataset.class_of({"Terre_nue_preview": 3, "Enduit_0_preview": 1}) == 2


def test_yolo_line():
    line = dataset.yolo_line(1, (0, 0, 640, 360), 1280, 720)
    assert line == "1 0.250000 0.250000 0.500000 0.500000"


def test_projection_of_the_optical_axis():
    camera = {"fx": 800, "fy": 800, "cx": 640, "cy": 360}
    rotation = dataset.rotation_matrix([0, 0, 0, 1])
    uv = dataset.project(np.array([[0, 0, 5], [0, 0, -5]]), [0, 0, 0], rotation, camera)
    assert uv[0].tolist() == [640, 360, 5]
    assert np.isnan(uv[1]).all()


def test_hidden_defect_is_not_labelled():
    def scene(hit_distance):
        def cast(origins, direction, multiple_hits):
            rays = np.arange(len(origins))
            return origins + direction * hit_distance, rays, rays

        return SimpleNamespace(ray=SimpleNamespace(intersects_location=cast))

    square = np.array([[-1, -1, 5], [1, -1, 5], [1, 1, 5], [-1, 1, 5]], float)
    centre = square.mean(axis=0)
    defect = {
        "id": 1,
        "class_id": 0,
        "samples": centre[None],
        "vertices": square,
        "centre": centre,
    }
    camera = {"fx": 800, "fy": 800, "cx": 640, "cy": 360, "width": 1280, "height": 720}
    point = {
        "camera_world_position": [0, 0, 0],
        "camera_world_orientation_xyzw": [0, 0, 0, 1],
    }
    boxes = dataset.annotate(point, [defect], scene(5), camera)
    assert boxes[0]["labelled"]
    assert boxes[0]["bbox"] == [480.0, 200.0, 800.0, 520.0]
    assert dataset.annotate(point, [defect], scene(2), camera) == []


def test_dataset_version_follows_content():
    record = {"point": "a", "image_sha256": "1", "labels": []}
    first = dataset.dataset_version([record])
    assert first == dataset.dataset_version([dict(record)])
    assert first != dataset.dataset_version([{**record, "labels": ["0 1 1 1 1"]}])


def test_defects_are_read_from_blender_export(tmp_path):
    path = tmp_path / "defects.json"
    triangle = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    item = {"tris": [triangle] * 60, "materials": {"Fissure_preview": 60}}
    path.write_text(json.dumps({"instances": {"4": item}}))
    (defect,) = dataset.load_defects(path)
    assert (defect["id"], defect["class_id"]) == (4, 0)
    assert len(defect["samples"]) == dataset.MAX_SAMPLES


def write_glb(path, vertices, triangles, translation):
    """Minimal binary glTF: one mesh, one translated node."""
    points = np.asarray(vertices, "<f4").tobytes()
    indices = np.asarray(triangles, "<u2").tobytes()
    binary = points + indices + b"\0" * (-len(points + indices) % 4)
    gltf = {
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"children": [1], "translation": translation}, {"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(vertices),
                "type": "VEC3",
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": 3 * len(triangles),
                "type": "SCALAR",
            },
        ],
        "bufferViews": [
            {"byteLength": len(points)},
            {"byteOffset": len(points), "byteLength": len(indices)},
        ],
    }
    text = json.dumps(gltf).encode()
    text += b" " * (-len(text) % 4)
    total = 28 + len(text) + len(binary)
    header = np.array([0x46546C67, 2, total, len(text), 0x4E4F534A], "<u4").tobytes()
    chunk = np.array([len(binary), 0x004E4942], "<u4").tobytes()
    path.write_bytes(header + text + chunk + binary)


def test_glb_geometry_with_node_transforms(tmp_path):
    path = tmp_path / "scene.glb"
    triangle = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    write_glb(path, triangle, [[0, 1, 2]], [10, 0, 0])
    vertices, faces = dataset.read_glb_geometry(path)
    assert vertices.tolist() == [[10, 0, 0], [11, 0, 0], [10, 1, 0]]
    assert faces.tolist() == [[0, 1, 2]]


def test_node_matrix_is_column_major():
    matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 5, 6, 7, 1]
    assert dataset.node_matrix({"matrix": matrix})[:3, 3].tolist() == [5, 6, 7]
    assert dataset.node_matrix({"scale": [2, 2, 2]})[0, 0] == 2


def test_build_writes_a_yolo_dataset(tmp_path, monkeypatch):
    reference, truth = tmp_path / "reference", tmp_path / "truth"
    (reference / "images").mkdir(parents=True)
    truth.mkdir()
    points = {}
    for name in ("B01_x", "B09_x", "B11_x"):
        photo = reference / "images" / f"{name}.jpg"
        photo.write_bytes(name.encode())
        points[name] = {
            "building": name[:3],
            "sha256": hashlib.sha256(name.encode()).hexdigest(),
            "camera_world_position": [0, 0, 0],
            "camera_world_orientation_xyzw": [0, 0, 0, 1],
        }
    (reference / "inventory.json").write_text(json.dumps({"points": points}))
    camera = {"fx": 800, "fy": 800, "cx": 640, "cy": 360, "width": 1280, "height": 720}
    (truth / "photos.json").write_text(json.dumps(camera))
    square = [[-1, -1, 5], [1, -1, 5], [1, 1, 5], [-1, 1, 5]]
    item = {"tris": [square], "materials": {"Rouille_preview": 1}}
    (truth / "defects_world.json").write_text(json.dumps({"instances": {"1": item}}))

    def cast(origins, direction, multiple_hits):
        rays = np.arange(len(origins))
        return origins + direction * 5, rays, rays

    scene = SimpleNamespace(ray=SimpleNamespace(intersects_location=cast))
    monkeypatch.setattr(dataset, "load_scene", lambda path: scene)
    args = SimpleNamespace(
        reference=reference,
        ground_truth=truth,
        scene=None,
        output=tmp_path / "out",
        every=1,
    )
    manifest = dataset.build(args)
    assert {k: v["images"] for k, v in manifest["splits"].items()} == {
        "train": 1,
        "val": 1,
        "test": 1,
    }
    label = (args.output / "labels/test/B11_x.txt").read_text()
    assert label == "3 0.500000 0.500000 0.250000 0.444444\n"
    assert "names:\n  0: crack" in (args.output / "data.yaml").read_text()
    (reference / "images/B01_x.jpg").write_bytes(b"altered")
    with pytest.raises(ValueError):
        dataset.build(args)


def test_box_precision_cannot_drift_below_the_champion():
    """Real case of 2026-12-19: version 7 against version 5."""
    rules = load_config()["gate"]
    champion = {"f1": 0.799, "map50": 0.810, "map50_95": 0.589, "recall": 0.723}
    candidate = {"f1": 0.806, "map50": 0.811, "map50_95": 0.570, "recall": 0.743}
    decision = gate.decide(
        candidate | {"per_class": {}}, champion | {"per_class": {}}, rules
    )
    assert decision == {
        "promote": False,
        "reasons": ["map50_95 0.570 < champion 0.589"],
    }
