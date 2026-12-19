"""Rules of the dataset, the promotion gate and the registry."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from training import build_dataset as dataset
from training import gate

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
