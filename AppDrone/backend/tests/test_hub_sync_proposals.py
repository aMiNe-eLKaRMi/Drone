"""Proposed classification of a photo: never a validation, never a false « no defect »."""
from datetime import datetime, timezone
from types import SimpleNamespace as Object

import pytest

from app.config import settings
from app.hub import sync


def photo(**values):
    defaults = dict(run_id="run-1", image_sha256="abc", attachment=Object(storage_key="a.jpg"),
                    validation_status="not_validated", final_status=None)
    return Object(**{**defaults, **values})


def finding(name, review="pending", reviewer=None, origin="model"):
    return Object(class_name=name, origin=origin, review_status=review, reviewed_by_id=reviewer,
                  reviewed_at=datetime(2026, 12, 1, tzinfo=timezone.utc))


def result(status, findings=(), provider="reference"):
    return Object(id=7, status=status, findings=list(findings), provider=provider, summary_fr="Résumé")


def propose(target, provider=None, cache=None, identity=None):
    sync._propose(None, provider, target, "m1", "a.jpg", cache or {}, identity)
    return target


@pytest.fixture
def capture(tmp_path, monkeypatch):
    """One photo on disk with its capture metadata."""
    frames = tmp_path / "run-1/inspection_frames"
    frames.mkdir(parents=True)
    (frames / "a.json").write_text('{"x": 1}')
    (tmp_path / "a.jpg").write_bytes(b"image")
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path)
    monkeypatch.setattr(settings, "storage_path", tmp_path)
    return frames


@pytest.mark.parametrize("metadata, key", [
    ({"mission_id": "m", "run_id": "r"}, "mission:m"), ({"run_id": "r"}, "run:r"), (None, None),
])
def test_sorties_are_grouped_by_mission(metadata, key):
    assert sync._key_for(Object(source_metadata=metadata)) == key


@pytest.mark.parametrize("status, expected, types", [
    ("defect_detected", "defect", ["bulge", "crack"]), ("no_defect", "no_defect", []), ("unknown", "to_review", []),
])
def test_photo_identical_to_the_reference(status, expected, types):
    point = Object(reference_sha256="abc", status=status, defect_types=["crack", "bulge", "crack"], point_id="P1")
    target = propose(photo(), identity={("run-1", "a.jpg"): point})
    assert (target.proposed_status, target.proposed_types) == (expected, types)
    assert target.proposed_detail["match_status"] == "identical"
    assert target.validation_status == "not_validated"


def test_same_name_with_another_content_is_not_identical():
    point = Object(reference_sha256="other", status="no_defect", defect_types=[], point_id="P1")
    target = propose(photo(), identity={("run-1", "a.jpg"): point})
    assert (target.proposed_status, target.proposed_source) == ("to_review", "none")


@pytest.mark.parametrize("stored, expected, types", [
    (result("defects_found", [finding("crack"), finding("leakage", origin="human")]), "defect", ["crack"]),
    (result("defects_found"), "to_review", []),
    (result("no_defect"), "no_defect", []),
    (result("failed"), "to_review", []),
])
def test_stored_result_is_a_proposal_only(stored, expected, types):
    target = propose(photo(), cache={"run/m1/run-1/a.jpg": stored})
    assert (target.proposed_status, target.proposed_types) == (expected, types)
    assert target.validation_status == "not_validated"


@pytest.mark.parametrize("review, status, types", [
    ("confirmed", "defect", ["crack"]), ("rejected", "no_defect", []),
])
def test_human_review_is_carried_over(review, status, types):
    stored = result("defects_found", [finding("crack", review, reviewer=3)])
    target = propose(photo(), cache={"run/m1/run-1/a.jpg": stored})
    assert (target.final_status, target.final_types) == (status, types)
    assert (target.validation_status, target.validated_by_id) == ("validated", 3)


@pytest.mark.parametrize("status, names, expected", [
    ("defects_found", ["crack", "crack"], "defect"), ("no_defect", [], "no_defect"), ("uncertain", [], "to_review"),
])
def test_provider_answer(capture, status, names, expected):
    answer = Object(status=status, defects=[Object(class_name=name) for name in names])
    provider = Object(analyze_photo=lambda meta, data: (answer, {"point_id": "P1", "match_status": "near"}))
    target = propose(photo(), provider)
    assert (target.proposed_status, target.proposed_types) == (expected, sorted(set(names)))
    assert target.proposed_detail["point_id"] == "P1"


def test_unavailable_reference_is_never_no_defect(capture):
    def fail(meta, data):
        raise RuntimeError("reference unavailable")

    target = propose(photo(), Object(analyze_photo=fail))
    assert (target.proposed_status, target.proposed_types) == ("to_review", [])


def test_sidecar_stays_inside_the_runs_folder(capture):
    assert sync._sidecar("run-1", "a.jpg") == {"x": 1}
    assert sync._sidecar("", "a.jpg") is None
    assert sync._sidecar("../../etc", "a.jpg") is None
    (capture / "b.json").write_text("[1]")
    (capture / "c.json").write_text("{")
    assert sync._sidecar("run-1", "b.jpg") is None
    assert sync._sidecar("run-1", "c.jpg") is None


def test_reference_identity_tolerates_a_missing_reference():
    def fail(silent):
        raise OSError("missing")

    point = Object(source_run_id="r", source_image_name="a.jpg")
    assert sync._reference_identity(None) == {}
    assert sync._reference_identity(Object(_load=fail)) == {}
    assert sync._reference_identity(Object(_load=lambda silent: None)) == {}
    loaded = Object(_load=lambda silent: (Object(points={"P": point}),))
    assert sync._reference_identity(loaded) == {("r", "a.jpg"): point}
