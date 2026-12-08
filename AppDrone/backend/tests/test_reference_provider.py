"""ReferenceDefectProvider: lookup of the pre-annotated simulation reference.

A new photo inherits the annotations of its permanent inspection point only
when the environment, the camera pose and the view all match. No external call
is made, a missing reference is never « no defect », the human review chain
(finding -> anomaly -> report) is the same as for any provider.
"""
import hashlib
import io
import json
import math

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.ai import photos
from app.ai.reference import (ReferenceDefectProvider, ReferenceFile, angle_deg, point_id_for, similarity,
                              view_signature)
from app.ai.service import AnalysisEngine, queue_reference_analysis, set_engine
from app.config import settings
from app.database import SessionLocal
from app.models import AiAnalysisJob, AiAnalysisTask, Anomaly, Building, User

ENV = "c7aaf2cc245ae1badfede8e2df5a8a2178e384de613ee2cdaf2b360ac975ae4a"
MISSION_A = "aaaaaaaa-0000-4000-8000-000000000001"
MISSION_B = "bbbbbbbb-0000-4000-8000-000000000002"
SHIFT = [-54.17, 44.08, -0.48]  # world_to_odom recorded by the capture pipeline
Q = [-0.51, -0.489, 0.49, 0.51]


def facade(seed=0, crack=False):
    image = Image.new("RGB", (640, 360), (190, 170, 150))
    draw = ImageDraw.Draw(image)
    for i in range(0, 640, 64):
        draw.rectangle([i + 8 + seed, 60, i + 40 + seed, 140], fill=(60, 80, 100))
    if crack:
        draw.line([300, 200, 330, 340], fill=(40, 30, 25), width=3)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=92)
    return out.getvalue()


def coverage(facade_ref="FAC1", floor="E00", sample=0.0625):
    return ["SAADA-PREVIEW-42-B01", f"SAADA-PREVIEW-42-B01-{facade_ref}", f"SAADA-PREVIEW-42-B01-{floor}", sample]


def sidecar(data, key, world_position, orientation=Q, env=ENV, mission=MISSION_A):
    return {"accepted": True, "phase": "initial", "image_sha256": hashlib.sha256(data).hexdigest(),
            "camera_pose": {"frame_id": "odom", "position": [p + s for p, s in zip(world_position, SHIFT)],
                            "orientation_xyzw": orientation},
            "inspection_context": {"asset_sha256": env, "coverage_key": json.dumps(key),
                                   "coordinate_transform": {"world_to_odom": SHIFT},
                                   "mission_target_references": {
                                       "building_ref": key[0], "facade_ref": key[1], "floor_ref": key[2],
                                       "coverage_key": json.dumps(key), "apartment_association": "to_confirm"}}}


def ref_point(key, data, status, defects=(), position=(10.0, 5.0, 3.0)):
    defects = list(defects)
    names = sorted({d["type"] for d in defects})
    return {"point_id": point_id_for(key), "coverage_key": key, "building": "B01", "facade": key[1].rsplit("-", 1)[-1],
            "floor": key[2].rsplit("-", 1)[-1], "apartment": None, "reference_image": f"images/{point_id_for(key)}.jpg",
            "reference_sha256": hashlib.sha256(data).hexdigest(), "reference_view_signature": view_signature(data),
            "camera_world_position": list(position), "camera_world_orientation_xyzw": Q,
            "source_mission_id": MISSION_A, "source_run_id": "full_inspection_20261207_140000_1",
            "source_image_name": "initial_0001_1.jpg", "status": status,
            "defect_types": names if status == "defect_detected" else [status],
            "class_ids": sorted({d["class_id"] for d in defects}), "defects": defects,
            "justification": "Observation visuelle de test.", "human_review_status": "pending",
            "analysis_source": "claude_vision", "analyzed_at": "2026-12-07T14:00:00Z"}


CRACK = {"type": "crack", "class_id": 0, "location": "centre bas", "description": "Fissure oblique.", "certainty": "high"}
RUST = {"type": "corrosion", "class_id": 3, "location": "garde-corps", "description": "Traces de rouille.",
        "certainty": "medium"}


@pytest.fixture()
def reference(tmp_path):
    base = tmp_path / "reference"
    (base / "images").mkdir(parents=True)
    pts = {}
    cases = [(coverage("FAC1", "E00", 0.0625), facade(0, crack=True), "defect_detected", [CRACK, RUST]),
             (coverage("FAC1", "E01", 0.0625), facade(3), "no_defect", []),
             (coverage("FAC2", "E00", 0.5), facade(6), "needs_review", [])]
    for key, data, status, defects in cases:
        point = ref_point(key, data, status, defects)
        (base / point["reference_image"]).write_bytes(data)
        pts[point["point_id"]] = point
    doc = {"schema_version": "1.0", "source": "claude_vision_reference", "environment": "residence_saada",
           "environment_version": ENV, "camera": {"width": 640, "height": 360}, "generated_at": "2026-12-07T14:00:00Z",
           "points": pts}
    path = base / "image_defects.json"
    path.write_text(json.dumps(doc))
    return path


@pytest.fixture()
def provider(reference):
    return ReferenceDefectProvider(reference)


def test_point_id_is_permanent_and_independent_of_the_file_name():
    key = coverage("FAC4", "E00", 0.08333333)
    assert point_id_for(key) == point_id_for(json.dumps(key)) == "B01_FAC4_E00_P0.083333"
    assert point_id_for(coverage("FAC4", "E00", 0.0833333301)) == "B01_FAC4_E00_P0.083333"
    assert point_id_for(coverage("FAC3", "E00", 0.08333333)) != point_id_for(key)


def test_schema_rejects_incoherent_references(reference):
    doc = json.loads(reference.read_text())
    point = next(iter(doc["points"].values()))
    ReferenceFile.model_validate(doc)
    bad = json.loads(json.dumps(doc))
    next(iter(bad["points"].values()))["class_ids"] = [1]          # does not match the defects
    with pytest.raises(ValueError):
        ReferenceFile.model_validate(bad)
    bad = json.loads(json.dumps(doc))
    next(iter(bad["points"].values()))["defects"][0]["class_id"] = 2  # crack is class 0
    with pytest.raises(ValueError):
        ReferenceFile.model_validate(bad)
    bad = json.loads(json.dumps(doc))
    next(iter(bad["points"].values()))["reference_image"] = "../../etc/passwd"
    with pytest.raises(ValueError):
        ReferenceFile.model_validate(bad)
    bad = json.loads(json.dumps(doc))
    bad["points"]["wrong_key"] = bad["points"].pop(point["point_id"])
    with pytest.raises(ValueError):
        ReferenceFile.model_validate(bad)


def test_same_point_in_another_mission_with_another_file_name_gets_all_reference_defects(provider):
    data = facade(0, crack=True)
    answer, info = provider.analyze_photo(sidecar(data, coverage("FAC1", "E00", 0.0625), [10.2, 5.1, 3.0],
                                                  mission=MISSION_B), data)
    assert info["match_status"] == "matched" and info["point_id"] == "B01_FAC1_E00_P0.062500"
    assert answer.status == "defects_found" and answer.needs_human_review is True
    assert [d.class_name for d in answer.defects] == ["crack", "corrosion"]   # several anomalies on one photo
    assert answer.defects[0].visual_location_fr == "centre bas" and answer.defects[0].uncertainty == "low"
    assert "pas une détection IA en temps réel" in answer.summary_fr
    assert info["position_error_m"] < 0.3 and info["view_similarity"] == 1.0


def test_no_defect_reference_is_returned_only_for_a_matching_point(provider):
    data = facade(3)
    answer, info = provider.analyze_photo(sidecar(data, coverage("FAC1", "E01", 0.0625), [10.0, 5.0, 3.0]), data)
    assert info["match_status"] == "matched" and answer.status == "no_defect" and answer.defects == []


def test_human_reviewed_point_is_served_with_its_origin(reference):
    doc = json.loads(reference.read_text())
    pid = point_id_for(coverage("FAC1", "E01", 0.0625))
    doc["points"][pid] |= {"analysis_source": "human_review", "human_review_status": "confirmed"}
    reference.write_text(json.dumps(doc))
    data = facade(3)
    answer, info = ReferenceDefectProvider(reference).analyze_photo(
        sidecar(data, coverage("FAC1", "E01", 0.0625), [10.0, 5.0, 3.0]), data)
    assert info["match_status"] == "matched" and answer.status == "no_defect"
    assert info["reference_analysis_source"] == "human_review"
    assert info["reference_human_review_status"] == "confirmed"
    doc["points"][pid]["analysis_source"] = "automatic_guess"          # any other origin is refused
    with pytest.raises(ValueError):
        ReferenceFile.model_validate(doc)


def test_unknown_point_is_needs_review_never_no_defect(provider):
    data = facade(3)
    answer, info = provider.analyze_photo(sidecar(data, coverage("FAC3", "E05", 0.25), [10.0, 5.0, 3.0]), data)
    assert info["match_status"] == "reference_not_found" and answer.status == "needs_review"
    assert answer.defects == [] and answer.needs_human_review


def test_incompatible_view_position_orientation_or_environment_is_needs_review(provider):
    key, data = coverage("FAC1", "E00", 0.0625), facade(0, crack=True)
    far = provider.analyze_photo(sidecar(data, key, [14.0, 5.0, 3.0]), data)[1]
    assert far["match_status"] == "view_mismatch" and "position" in far["reason_fr"]
    turned = [0.0, 0.0, math.sin(math.radians(45) / 2), math.cos(math.radians(45) / 2)]
    assert angle_deg(Q, Q) < 1e-6 and angle_deg([0, 0, 0, 1], turned) == pytest.approx(45, abs=0.01)
    rotated = provider.analyze_photo(sidecar(data, key, [10.0, 5.0, 3.0], orientation=[0, 0, 0, 1]), data)[1]
    assert rotated["match_status"] == "view_mismatch" and "orientation" in rotated["reason_fr"]
    other_view = facade(30)
    assert similarity(view_signature(other_view), view_signature(data)) < 1.0
    sky = io.BytesIO()
    Image.new("RGB", (640, 360), (220, 225, 230)).save(sky, format="JPEG")
    blank = provider.analyze_photo(sidecar(sky.getvalue(), key, [10.0, 5.0, 3.0]), sky.getvalue())
    assert blank[1]["match_status"] == "view_mismatch" and blank[0].status == "needs_review"
    env = provider.analyze_photo(sidecar(data, key, [10.0, 5.0, 3.0], env="0" * 64), data)
    assert env[1]["match_status"] == "environment_changed" and env[0].status == "needs_review"
    no_pose = sidecar(data, key, [10.0, 5.0, 3.0])
    no_pose.pop("camera_pose")
    assert provider.analyze_photo(no_pose, data)[1]["match_status"] == "metadata_missing"


def test_uncertain_reference_stays_needs_review(provider):
    data = facade(6)
    answer, info = provider.analyze_photo(sidecar(data, coverage("FAC2", "E00", 0.5), [10.0, 5.0, 3.0]), data)
    assert info["match_status"] == "matched" and answer.status == "needs_review"


def test_missing_reference_file_is_retryable_not_no_defect(tmp_path):
    from app.ai.reference import ProviderUnavailableError
    missing = ReferenceDefectProvider(tmp_path / "absent.json")
    assert missing.status()["available"] is False
    with pytest.raises(ProviderUnavailableError):
        missing.analyze_photo({}, facade(0))


def test_unreadable_or_invalid_reference_never_blocks_startup(provider, monkeypatch):
    # Regression: a 0600 file owned by another user crashed the API lifespan through `model`.
    def denied(self):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(type(provider.path), "read_bytes", denied)
    provider._cache = None
    assert provider.model == "image_defects.json@absent"
    assert provider.match({}, facade(0)).status == "reference_unavailable"


# ----------------------------------------------------------- end-to-end in AppDrone

RUN_B = "full_inspection_20261207_150000_7"


@pytest.fixture()
def reference_stack(client, reference, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "reference")
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path / "runs")
    photos._run_cache.clear()
    run = tmp_path / "runs" / RUN_B
    frames = run / "inspection_frames"
    frames.mkdir(parents=True)
    (run / "app_mission.json").write_text(json.dumps({"mission_id": MISSION_B}))
    cases = [("capture_00045.jpg", coverage("FAC1", "E00", 0.0625), facade(0, crack=True)),   # renamed file
             ("capture_00046.jpg", coverage("FAC3", "E05", 0.25), facade(3))]                 # unknown point
    for name, key, data in cases:
        (frames / name).write_bytes(data)
        (frames / name.replace(".jpg", ".json")).write_text(json.dumps(
            sidecar(data, key, [10.1, 5.0, 3.0], mission=MISSION_B)))
    eng = AnalysisEngine(provider=ReferenceDefectProvider(reference))
    set_engine(eng)
    with SessionLocal() as db:
        building = db.scalars(select(Building).order_by(Building.id)).first()
        building.reference = "SAADA-PREVIEW-42-B01"
        db.commit()
    yield eng
    set_engine(None)


def drain(eng):
    count = 0
    while eng.process_next():
        count += 1
    return count


def test_imported_run_is_matched_automatically_once_and_reviewed_into_a_report(client, auth, reference_stack):
    eng = reference_stack
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin"))
        first = queue_reference_analysis(db, RUN_B, admin)
        again = queue_reference_analysis(db, RUN_B, admin)
        db.commit()
        assert first["queued"] == 2 and again["reason"] == "already_queued"          # idempotent per run
        source = queue_reference_analysis(db, "full_inspection_20261207_140000_1", admin)
        assert source == {"queued": 0, "reason": "reference_source_run"}             # never matched against itself
        assert db.scalar(select(AiAnalysisJob).where(AiAnalysisJob.id == first["job_id"])).total == 2
    assert drain(eng) == 2
    key_crack = f"run/{MISSION_B}/{RUN_B}/capture_00045.jpg"
    key_unknown = f"run/{MISSION_B}/{RUN_B}/capture_00046.jpg"
    result = client.get("/api/ai/results", params={"key": key_crack}, headers=auth["admin"]).json()["current"]
    assert result["provider"] == "reference" and result["status"] == "defects_found"
    assert result["requests_count"] == 0 and result["prompt_tokens"] == 0          # nothing sent outside
    assert result["reference_match"]["point_id"] == "B01_FAC1_E00_P0.062500"
    assert "référence préannotée" in result["disclaimer"]
    assert sorted(f["class_name"] for f in result["findings"]) == ["corrosion", "crack"]
    assert all(f["review_status"] == "pending" for f in result["findings"])
    unknown = client.get("/api/ai/results", params={"key": key_unknown}, headers=auth["admin"]).json()["current"]
    assert unknown["status"] == "needs_review" and unknown["findings"] == []
    assert unknown["reference_match"]["match_status"] == "reference_not_found"
    # Reference photo of the matched point, for the side-by-side display.
    image = client.get("/api/ai/reference/image", params={"point_id": "B01_FAC1_E00_P0.062500"},
                       headers=auth["admin"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    assert client.get("/api/ai/reference/image", params={"point_id": "B09_FAC1_E00_P0.5"},
                      headers=auth["admin"]).status_code == 404
    for role in ("client", "tech"):
        assert client.get("/api/ai/reference/image", params={"point_id": "B01_FAC1_E00_P0.062500"},
                          headers=auth[role]).status_code == 403
    # Human validation: one anomaly per finding, labelled as a reference match.
    crack = next(f for f in result["findings"] if f["class_name"] == "crack")
    review = client.post(f"/api/ai/findings/{crack['id']}/review", headers=auth["admin"], json={"decision": "confirm"})
    assert review.status_code == 200, review.text
    replay = client.post(f"/api/ai/findings/{crack['id']}/review", headers=auth["admin"], json={"decision": "confirm"})
    assert replay.json()["anomaly_id"] == review.json()["anomaly_id"]
    with SessionLocal() as db:
        anomaly = db.get(Anomaly, review.json()["anomaly_id"])
        assert anomaly.source == "ai_reference" and "référence préannotée" in anomaly.description
        # The inspection created for a reference match never calls itself an AI/Groq analysis.
        assert anomaly.inspection.title.startswith("Inspection drone (référence de simulation)")
        assert "Groq" not in anomaly.inspection.observations
        assert "pas une détection IA en temps réel" in anomaly.inspection.observations
        assert "constat de référence validé" in anomaly.title
        assert anomaly.source_metadata["attribution"] == "to_confirm"
        assert db.scalar(select(AiAnalysisTask).where(AiAnalysisTask.photo_key == key_crack)).status == "completed"
    # A second job on the same photos re-uses the stored result (no duplicate finding).
    status = client.get("/api/ai/status", headers=auth["admin"]).json()
    assert status["provider"] == "reference" and status["reference"]["points"] == 3
    assert status["configured"] is True and [p["name"] for p in status["providers"]] == ["reference", "groq", "yolo"]


def test_yolo_provider_setting_stays_disabled(client, auth, reference_stack, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "yolo")
    response = client.post("/api/ai/jobs", json={"photo_keys": [f"run/{MISSION_B}/{RUN_B}/capture_00045.jpg"]},
                           headers=auth["admin"])
    assert response.status_code == 409 and "YOLO" in response.json()["detail"]


def test_interrupted_analysis_resumes_after_restart_without_duplicates(client, auth, reference_stack, reference):
    """Backend restart in the middle of an import: the task is resumed, never duplicated."""
    from app.models import AiAnalysisResult, AiFinding
    eng = reference_stack
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin"))
        job = queue_reference_analysis(db, RUN_B, admin)
        db.commit()
        claimed = eng.claim(db)                         # worker took a task, then the API died
        assert claimed is not None and claimed.status == "processing"
    restarted = AnalysisEngine(provider=ReferenceDefectProvider(reference))   # new process, same database
    set_engine(restarted)
    assert restarted.recover() == 1
    assert drain(restarted) == 2
    with SessionLocal() as db:
        again = queue_reference_analysis(db, RUN_B, db.scalar(select(User).where(User.role == "admin")))
        db.commit()
        assert again["reason"] == "already_queued"      # repeated import after restart: nothing new queued
        tasks = db.scalars(select(AiAnalysisTask).where(AiAnalysisTask.job_id == job["job_id"])).all()
        assert sorted(t.status for t in tasks) == ["completed", "needs_review"]
        keys = [t.photo_key for t in db.scalars(select(AiAnalysisTask)).all()]
        assert len(keys) == len(set(keys))              # one task per photo
        current = db.scalars(select(AiAnalysisResult).where(AiAnalysisResult.current.is_(True))).all()
        assert len(current) == len({r.photo_key for r in current}) == 2
        crack_key = f"run/{MISSION_B}/{RUN_B}/capture_00045.jpg"
        crack = db.scalar(select(AiAnalysisResult).where(AiAnalysisResult.photo_key == crack_key,
                                                          AiAnalysisResult.current.is_(True)))
        findings = db.scalars(select(AiFinding).where(AiFinding.result_id == crack.id)).all()
        assert sorted(f.class_name for f in findings) == ["corrosion", "crack"]   # fixture, not real data
    assert drain(restarted) == 0
