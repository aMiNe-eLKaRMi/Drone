"""Post-flight vision analysis: provider client, quotas, queue, cache, review.

No test reaches the network: the Groq client is exercised with a fake
``urlopen`` and the engine with a scripted fake provider. A temporary
DataSum-like folder is used; the real DataSum is never touched.
"""
import base64
import csv
import hashlib
import io
import json
import socket
import urllib.error
from email.message import Message

import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw
from pydantic import ValidationError
from sqlalchemy import select

from app import archive_gallery
from app.ai import imaging
from app.ai.groq import GroqVisionProvider, parse_duration, rate_snapshot
from app.ai.provider import (AuthenticationFailed, InvalidResponse, ProviderCall, ProviderUnavailable, RateLimited,
                             RequestRejected)
from app.ai.quota import QuotaGate, backoff_seconds
from app.ai.schemas import BBox, ModelAnswer
from app.ai.service import AnalysisEngine, cache_key, set_engine
from app.config import settings
from app.database import SessionLocal
from app.models import AiAnalysisTask, AiFinding, Anomaly, Attachment, Building, Inspection

MISSION = "3348e5b1-0034-4311-8737-cb3cae4f30c9"
SECRET = "gsk_test_secret_never_shown_0123456789"


def answer(status="no_defect", defects=(), regions=(), quality="good", uncertainty="low"):
    return ModelAnswer.model_validate({
        "status": status, "defects": list(defects), "image_quality": {"level": quality, "issues": []},
        "overall_uncertainty": uncertainty, "needs_human_review": status != "no_defect",
        "regions_to_inspect": list(regions), "summary_fr": "Résumé de test."})


def crack(x=.1, y=.1, w=.2, h=.2, uncertainty="medium", cls="crack"):
    return {"class_name": cls, "description_fr": "Fissure fine verticale dans l’enduit.",
            "visual_location_fr": "partie gauche", "bbox": {"x": x, "y": y, "w": w, "h": h},
            "visual_cues": ["ligne sombre irrégulière"], "uncertainty": uncertainty}


class FakeProvider:
    name, model = "groq", "fake-vision"

    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls = []

    def analyze(self, jpeg, *, tile=False):
        self.calls.append((len(jpeg), tile))
        item = self.script.pop(0) if self.script else answer()
        if isinstance(item, Exception):
            raise item
        return ProviderCall(answer=item, prompt_tokens=800, completion_tokens=60, latency_ms=300,
                            rate={"remaining_requests_day": 990, "remaining_tokens_minute": 6000})


def _facade(seed=0):
    image = Image.new("RGB", (1280, 720), (190, 170, 150))
    draw = ImageDraw.Draw(image)
    for i in range(0, 1280, 80):  # windows and joints: texture so the local check passes
        draw.rectangle([i + 10, 100, i + 50, 200], fill=(60 + seed, 80, 100))
        draw.line([i, 0, i, 720], fill=(150, 130, 120), width=2)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=90)
    return out.getvalue()


@pytest.fixture()
def datasum(tmp_path, monkeypatch):
    root = tmp_path / "DataSum" / "campagne_globale_test"
    (root / "metadata").mkdir(parents=True)
    monkeypatch.setattr(settings, "simulator_datasum_path", tmp_path / "DataSum")
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path / "runs")
    rows = []
    for index in range(4):
        name = f"B01_FAC1_E0{index}_p0.0625.jpg"
        data = _facade(index * 10) if index < 3 else b"not a jpeg at all"
        (root / name).write_bytes(data)
        sidecar = {"phase": "initial", "stamp": index, "inspection_context": {
            "mission_id": f"appdrone_{MISSION}", "mission_target_references": {
                "apartment_candidates": [f"SAADA-PREVIEW-42-B01-E0{index}-A01"], "apartment_association": "to_confirm"}}}
        (root / "metadata" / name.replace(".jpg", ".json")).write_text(json.dumps(sidecar))
        rows.append({"photo": name, "sidecar": f"metadata/{name.replace('.jpg', '.json')}", "coverage_key": f"k{index}",
                     "building": "SAADA-PREVIEW-42-B01", "facade": "SAADA-PREVIEW-42-B01-FAC1",
                     "floor": f"SAADA-PREVIEW-42-B01-E0{index}", "point_sample": "0.0625",
                     "apartment_association": "to_confirm", "source_run": "full_inspection_20261201_000000_1",
                     "request_id": f"r{index}", "image_sha256": hashlib.sha256(data).hexdigest(),
                     "pose_error_m": "0.02", "validation": "ok", "checkpoint_history": ""})
    with (root / "index.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    archive_gallery._index_cache.clear()
    return [f"archive/{MISSION}/{r['photo']}" for r in rows]


@pytest.fixture()
def ai(client, datasum, monkeypatch):
    monkeypatch.setattr(settings, "ai_analysis_enabled", True)
    monkeypatch.setattr(settings, "groq_api_key", type(settings.groq_api_key)(SECRET))
    monkeypatch.setattr(settings, "ai_mass_analysis_threshold", 2)
    provider = FakeProvider()
    eng = AnalysisEngine(provider=provider)
    eng.gate = QuotaGate(requests_per_minute=1000, tokens_per_minute=10**7)  # rate limits tested separately
    set_engine(eng)
    with SessionLocal() as db:
        building = db.scalars(select(Building).order_by(Building.id)).first()
        building.reference = "SAADA-PREVIEW-42-B01"
        db.commit()
    yield eng
    set_engine(None)


def drain(eng, limit=20):
    count = 0
    while count < limit and eng.process_next():
        count += 1
    return count


# ------------------------------------------------------------------ schemas
def test_answer_coherence_rules():
    with pytest.raises(ValidationError):
        answer("defects_found")  # defects_found without defect
    with pytest.raises(ValidationError):
        answer("no_defect", [crack()])
    with pytest.raises(ValidationError):
        answer("insufficient_quality", quality="good")
    with pytest.raises(ValidationError):
        BBox(x=.9, y=.1, w=.5, h=.1)  # outside the image
    with pytest.raises(ValidationError):
        ModelAnswer.model_validate({"status": "no_defect", "defects": [], "extra": 1, "image_quality": {
            "level": "good", "issues": []}, "overall_uncertainty": "low", "needs_human_review": False})
    assert answer("needs_review").needs_human_review is True


# ------------------------------------------------------------------ imaging
def test_tiles_cover_the_image_with_overlap():
    grid = imaging.tiles()
    assert len(grid) == 4
    assert grid[0].x == 0 and grid[-1].x + grid[-1].w == pytest.approx(1)
    assert grid[0].x + grid[0].w > grid[1].x  # overlap


def test_reproject_and_merge_duplicates_across_tiles():
    left, right = imaging.tiles()[0], imaging.tiles()[1]
    a = imaging.reproject(BBox(x=.9, y=.5, w=.1, h=.2), left)
    b = imaging.reproject(BBox(x=.05, y=.5, w=.1, h=.2), right)
    assert 0.5 < a.x < 0.6 and a.y == pytest.approx(.3)
    # Original x 0.48..0.57 seen from the left tile and 0.47..0.56 from the right one.
    merged = imaging.combine(None, [(left, answer("defects_found", [crack(.8, .5, .15, .2)])),
                                    (right, answer("defects_found", [crack(.12, .5, .15, .2)]))])
    assert merged.status == "defects_found"
    assert len(merged.defects) == 1  # same crack seen in the overlap
    other = imaging.combine(None, [(left, answer("defects_found", [crack(cls="corrosion")])),
                                   (right, answer("defects_found", [crack()]))])
    assert len(other.defects) == 2  # different classes are never merged
    assert b.x == pytest.approx(.43)  # right tile starts at 0.4


def test_combine_never_turns_quality_or_review_into_defects():
    full = answer("insufficient_quality", quality="unusable")
    assert imaging.combine(full, []).status == "insufficient_quality"
    assert imaging.combine(answer(), [(imaging.tiles()[0], answer("needs_review", uncertainty="high"))]).status == "needs_review"


def test_adaptive_tiles_only_where_needed():
    assert imaging.adaptive_tiles(answer()) == []
    assert imaging.adaptive_tiles(answer("needs_review", uncertainty="high")) == []
    region = {"x": .05, "y": .05, "w": .1, "h": .1}
    chosen = imaging.adaptive_tiles(answer("needs_review", regions=[region]))
    assert [t.index for t in chosen] == [0]
    assert imaging.adaptive_tiles(answer("insufficient_quality", quality="poor", regions=[region])) == []


def test_open_image_and_local_quality():
    with pytest.raises(imaging.UnreadableImage):
        imaging.open_image(b"garbage")
    with pytest.raises(imaging.UnreadableImage):
        imaging.open_image(b"")
    flat = io.BytesIO()
    Image.new("RGB", (800, 600), (0, 0, 0)).save(flat, format="JPEG")
    metrics = imaging.quality_metrics(imaging.open_image(flat.getvalue()))
    assert imaging.locally_unusable(metrics) and "très sombre" in metrics["local_issues"]
    good = imaging.quality_metrics(imaging.open_image(_facade()))
    assert not imaging.locally_unusable(good)
    encoded = imaging.encode(imaging.open_image(_facade()))
    assert Image.open(io.BytesIO(encoded)).getexif() == {}  # metadata dropped


# ------------------------------------------------------------------ groq client
class _Response(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v
        self.status = 200


def _http_error(code, headers=None, body=b'{"error":{"message":"limit"}}'):
    h = Message()
    for k, v in (headers or {}).items():
        h[k] = v
    return urllib.error.HTTPError("https://api.groq.com", code, "x", h, io.BytesIO(body))


def _provider(result):
    captured = {}

    def opener(request, timeout):
        captured["request"] = request
        if isinstance(result, Exception):
            raise result
        return result
    return GroqVisionProvider(SECRET, "qwen/qwen3.8-27b", 5, opener=opener), captured


def _completion(content):
    return json.dumps({"choices": [{"message": {"content": content}}],
                       "usage": {"prompt_tokens": 796, "completion_tokens": 40}}).encode()


def test_groq_success_parses_strict_answer_and_headers():
    body = _completion(answer("defects_found", [crack()]).model_dump_json())
    provider, captured = _provider(_Response(body, {"x-ratelimit-remaining-tokens": "5843",
                                                    "x-ratelimit-reset-tokens": "16.177s",
                                                    "x-ratelimit-remaining-requests": "999"}))
    call = provider.analyze(b"\xff\xd8jpeg", tile=False)
    assert call.answer.defects[0].class_name == "crack"
    assert call.prompt_tokens == 796 and call.rate["remaining_tokens_minute"] == 5843
    sent = json.loads(captured["request"].data)
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert captured["request"].full_url == "https://api.groq.com/openai/v1/chat/completions"
    assert SECRET not in json.dumps(sent) and SECRET not in repr(provider)
    assert "B01" not in json.dumps(sent)  # no identifier leaves the server


@pytest.mark.parametrize("error,expected", [
    (_http_error(429, {"retry-after": "7"}), RateLimited), (_http_error(401), AuthenticationFailed),
    (_http_error(403), AuthenticationFailed), (_http_error(503), ProviderUnavailable),
    (_http_error(413), RequestRejected), (socket.timeout("t"), ProviderUnavailable),
    (urllib.error.URLError("down"), ProviderUnavailable)])
def test_groq_errors_are_classified(error, expected):
    provider, _ = _provider(error)
    with pytest.raises(expected) as info:
        provider.analyze(b"jpeg")
    assert SECRET not in str(info.value)
    if expected is RateLimited:
        assert info.value.retry_after_s == 7


@pytest.mark.parametrize("content", ["", "not json", '{"status":"no_defect"}',
                                     '{"status":"maybe","defects":[],"image_quality":{"level":"good","issues":[]},'
                                     '"overall_uncertainty":"low","needs_human_review":false,"regions_to_inspect":[],"summary_fr":""}'])
def test_groq_invalid_answers_are_never_no_defect(content):
    provider, _ = _provider(_Response(_completion(content)))
    with pytest.raises(InvalidResponse):
        provider.analyze(b"jpeg")


def test_provider_messages_are_redacted():
    body = b'{"error":{"message":"Rate limit reached in organization `org_01m90kvvr4egk` (key gsk_abcDEF123)"}}'
    provider, _ = _provider(_http_error(429, {"retry-after": "8"}, body))
    with pytest.raises(RateLimited) as info:
        provider.analyze(b"jpeg")
    assert "org_01m90kvvr4egk" not in str(info.value) and "gsk_abcDEF123" not in str(info.value)
    assert "org_***" in str(info.value)


def test_missing_key_is_an_authentication_error():
    with pytest.raises(AuthenticationFailed):
        GroqVisionProvider("", "m").analyze(b"jpeg")


def test_durations_and_snapshot():
    assert parse_duration("2m59.56s") == pytest.approx(179.56)
    assert parse_duration("7.66s") == pytest.approx(7.66)
    assert parse_duration("120ms") == pytest.approx(.12)
    assert parse_duration("1h2m") == pytest.approx(3720)
    assert parse_duration("12") == 12 and parse_duration("soon") is None and parse_duration(None) is None
    assert rate_snapshot(None) == {}


# ------------------------------------------------------------------ quota
def test_quota_gate_rpm_tpm_and_blocks():
    now = [0.0]
    gate = QuotaGate(requests_per_minute=2, tokens_per_minute=7000, clock=lambda: now[0])
    assert gate.reserve(3000) == 0 and gate.reserve(3000) == 0
    assert gate.reserve(3000) > 0  # rpm and tpm both exhausted
    now[0] = 61
    assert gate.reserve(3000) == 0
    gate.block(30, "test")
    assert gate.reserve(100) == pytest.approx(30)
    assert gate.snapshot()["block_reason"] == "test"
    gate.observe({"remaining_tokens_minute": 10, "reset_tokens_s": 50}, 3000)
    assert gate.blocked_for() == pytest.approx(50)
    with pytest.raises(ValueError):
        gate.reserve(99999)
    assert [backoff_seconds(n) for n in (1, 2, 3)] == [5, 10, 20] and backoff_seconds(30) == 300


# ------------------------------------------------------------------ API and queue
def test_key_never_exposed_and_admin_only(client, auth, ai):
    status = client.get("/api/ai/status", headers=auth["admin"])
    assert status.status_code == 200
    assert SECRET not in status.text and status.json()["configured"] is True
    assert status.json()["counts"]["photos"] == 4
    for role in ("client", "tech"):
        assert client.get("/api/ai/status", headers=auth[role]).status_code == 403
        assert client.post("/api/ai/jobs", json={"photo_keys": []}, headers=auth[role]).status_code == 403
    assert client.get("/api/ai/status").status_code == 401


def test_job_standard_analysis_review_and_anomaly(client, auth, ai, datasum):
    ai.provider.script = [answer("defects_found", [crack(), crack(.6, .6, .1, .1, cls="corrosion")])]
    job = client.post("/api/ai/jobs", json={"photo_keys": [datasum[0]], "mode": "standard",
                                            "idempotency_key": "job-1"}, headers=auth["admin"])
    assert job.status_code == 201, job.text
    replay = client.post("/api/ai/jobs", json={"photo_keys": [datasum[0]], "idempotency_key": "job-1"},
                         headers=auth["admin"])
    assert replay.json()["id"] == job.json()["id"] and replay.json()["idempotent_replay"]
    assert drain(ai) == 1
    detail = client.get(f"/api/ai/jobs/{job.json()['id']}", headers=auth["admin"]).json()
    assert detail["status"] == "completed" and detail["counts"] == {"completed": 1} and detail["requests_sent"] == 1
    result = client.get("/api/ai/results", params={"key": datasum[0]}, headers=auth["admin"]).json()["current"]
    assert result["status"] == "defects_found" and result["model"] == "fake-vision" and len(result["findings"]) == 2
    assert "probabilité calibrée" in result["disclaimer"]
    first, second = result["findings"]
    # Correct the class and the box, then confirm: one anomaly, Groq provenance, apartment to confirm.
    review = client.post(f"/api/ai/findings/{first['id']}/review", headers=auth["admin"], json={
        "decision": "confirm", "class_name": "leakage", "bbox": {"x": .1, "y": .1, "w": .3, "h": .3}})
    assert review.status_code == 200, review.text
    assert review.json()["original_class_name"] == "crack" and review.json()["anomaly_id"]
    again = client.post(f"/api/ai/findings/{first['id']}/review", headers=auth["admin"], json={"decision": "confirm"})
    assert again.json()["anomaly_id"] == review.json()["anomaly_id"]  # idempotent
    assert client.post(f"/api/ai/findings/{first['id']}/review", headers=auth["admin"],
                       json={"decision": "reject"}).status_code == 409
    assert client.post(f"/api/ai/findings/{second['id']}/review", headers=auth["admin"],
                       json={"decision": "reject", "note": "reflet"}).json()["review_status"] == "rejected"
    with SessionLocal() as db:
        anomaly = db.get(Anomaly, review.json()["anomaly_id"])
        assert anomaly.source == "ai_groq" and anomaly.status == "confirmed" and anomaly.category == "humidity"
        assert anomaly.apartments == [] and anomaly.source_metadata["attribution"] == "to_confirm"
        assert anomaly.source_metadata["model_class_name"] == "crack"
        inspection = db.get(Inspection, anomaly.inspection_id)
        assert inspection.source == "ai_analysis" and inspection.published is False
        assert inspection.review_status == "draft"
        assert db.scalar(select(Attachment).where(Attachment.inspection_id == inspection.id)).visibility == "internal"
    proposal = client.get(f"/api/ai/findings/{first['id']}/revisit-proposal", headers=auth["admin"]).json()
    assert proposal["scope"] == "apartments" and "planifiée" in proposal["notice"]
    assert client.get(f"/api/ai/findings/{second['id']}/revisit-proposal", headers=auth["admin"]).status_code == 409
    manual = client.post(f"/api/ai/results/{result['id']}/findings", headers=auth["admin"],
                         json={"class_name": "bulge", "description_fr": "Gonflement vu par l’inspecteur."})
    assert manual.status_code == 201 and manual.json()["origin"] == "manual"
    status = client.get("/api/ai/status", headers=auth["admin"]).json()
    assert status["counts"]["with_defects"] == 1 and status["quota"]["requests_today"] == 1


def test_cache_prevents_a_second_request_and_force_bypasses_it(client, auth, ai, datasum):
    for _ in range(2):
        assert client.post("/api/ai/jobs", json={"photo_keys": [datasum[1]]}, headers=auth["admin"]).status_code == 201
        drain(ai)
    assert len(ai.provider.calls) == 1
    with SessionLocal() as db:
        assert db.scalars(select(AiAnalysisTask).order_by(AiAnalysisTask.id.desc())).first().from_cache
    client.post("/api/ai/jobs", json={"photo_keys": [datasum[1]], "force": True}, headers=auth["admin"])
    drain(ai)
    assert len(ai.provider.calls) == 2
    assert cache_key("a" * 64, "groq", "m", "standard") != cache_key("a" * 64, "groq", "m", "detailed")


def test_detailed_and_adaptive_modes_use_tiles(client, auth, ai, datasum):
    client.post("/api/ai/jobs", json={"photo_keys": [datasum[0]], "mode": "detailed"}, headers=auth["admin"])
    drain(ai)
    assert [tile for _, tile in ai.provider.calls] == [True] * 4
    ai.provider.calls.clear()
    ai.provider.script = [answer("needs_review", regions=[{"x": .05, "y": .05, "w": .1, "h": .1}]),
                          answer("defects_found", [crack()])]
    client.post("/api/ai/jobs", json={"photo_keys": [datasum[1]], "mode": "adaptive"}, headers=auth["admin"])
    drain(ai)
    assert [tile for _, tile in ai.provider.calls] == [False, True]
    current = client.get("/api/ai/results", params={"key": datasum[1]}, headers=auth["admin"]).json()["current"]
    assert current["status"] == "defects_found" and current["requests_count"] == 2
    assert current["findings"][0]["bbox"]["x"] < .6  # re-projected into the original image


def test_mass_analysis_requires_confirmation_and_dedup(client, auth, ai, datasum):
    scope = {"scope": "mission", "mission_id": MISSION}
    refused = client.post("/api/ai/jobs", json=scope, headers=auth["admin"])
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "confirmation_required"
    assert not ai.provider.calls
    accepted = client.post("/api/ai/jobs", json=scope | {"confirm_mass": True}, headers=auth["admin"])
    assert accepted.status_code == 201 and accepted.json()["total"] == 4
    duplicate = client.post("/api/ai/jobs", json={"photo_keys": datasum[:2]}, headers=auth["admin"])
    assert duplicate.status_code == 409  # already queued: no double analysis
    cancel = client.post(f"/api/ai/jobs/{accepted.json()['id']}/cancel", headers=auth["admin"])
    assert cancel.json()["status"] == "cancelled" and cancel.json()["counts"] == {"cancelled": 4}
    assert drain(ai) == 0 and not ai.provider.calls
    assert client.post(f"/api/ai/jobs/{accepted.json()['id']}/cancel", headers=auth["admin"]).status_code == 409


def test_failures_rate_limits_auth_and_recovery(client, auth, ai, datasum):
    # Corrupted photo: failed, explicit, no request sent.
    job = client.post("/api/ai/jobs", json={"photo_keys": [datasum[3]]}, headers=auth["admin"]).json()
    drain(ai)
    detail = client.get(f"/api/ai/jobs/{job['id']}", headers=auth["admin"]).json()
    assert detail["status"] == "failed" and detail["errors"][0]["error_code"] == "unreadable_image"
    assert not ai.provider.calls
    # 429: waits, the attempt is not counted, the gate is blocked.
    ai.provider.script = [RateLimited("429", retry_after_s=30)]
    job = client.post("/api/ai/jobs", json={"photo_keys": [datasum[0]]}, headers=auth["admin"]).json()
    drain(ai, limit=1)
    with SessionLocal() as db:
        task = db.scalar(select(AiAnalysisTask).where(AiAnalysisTask.job_id == job["id"]))
        assert task.status == "rate_limited" and task.attempts == 0 and task.result_id is None
    assert ai.gate.blocked_for() > 0
    ai.gate._blocked_until = 0
    # 5xx then invalid answer: retried with backoff, never stored as "no defect".
    ai.provider.script = [ProviderUnavailable("503"), InvalidResponse("bad")]
    with SessionLocal() as db:
        task = db.get(AiAnalysisTask, task.id)
        task.next_attempt_at = task.created_at
        db.commit()
    for _ in range(2):
        ai.process_next()
        with SessionLocal() as db:
            task = db.get(AiAnalysisTask, task.id)
            assert task.status == "queued" and task.result_id is None
            task.next_attempt_at = task.created_at
            db.commit()
    # 401: task failed and the provider paused until an administrator resumes it.
    ai.provider.script = [AuthenticationFailed("401")]
    ai.process_next()
    status = client.get("/api/ai/status", headers=auth["admin"]).json()
    assert status["paused_reason"] and status["counts"]["failed"] >= 1
    assert ai.process_next() is False
    assert client.post("/api/ai/provider/resume", headers=auth["admin"]).status_code == 200
    retry = client.post(f"/api/ai/jobs/{job['id']}/retry", headers=auth["admin"])
    assert retry.status_code == 200 and retry.json()["counts"] == {"queued": 1}
    # Restart while processing: the task goes back to the queue.
    with SessionLocal() as db:
        task = db.get(AiAnalysisTask, task.id)
        task.status = "processing"
        db.commit()
    assert AnalysisEngine(provider=FakeProvider()).recover() == 1
    drain(ai)
    with SessionLocal() as db:
        assert db.get(AiAnalysisTask, task.id).status == "completed"
        assert db.scalar(select(AiFinding)) is None


def test_daily_ceiling_and_disabled_service(client, auth, ai, datasum, monkeypatch):
    monkeypatch.setattr(settings, "groq_max_daily_requests", 1)
    client.post("/api/ai/jobs", json={"photo_keys": datasum[:2]}, headers=auth["admin"])
    drain(ai)
    with SessionLocal() as db:
        statuses = sorted(t.status for t in db.scalars(select(AiAnalysisTask)))
    assert statuses == ["completed", "rate_limited"] and len(ai.provider.calls) == 1
    monkeypatch.setattr(settings, "ai_analysis_enabled", False)
    assert client.post("/api/ai/jobs", json={"photo_keys": [datasum[2]]}, headers=auth["admin"]).status_code == 409


def test_photo_listing_filters_and_image(client, auth, ai, datasum):
    listing = client.get("/api/ai/photos", params={"mission_id": MISSION, "status": "not_analyzed"},
                         headers=auth["admin"]).json()
    assert listing["total"] == 4 and listing["facades"] == ["SAADA-PREVIEW-42-B01-FAC1"]
    assert "archive" not in listing["items"][0] and "path" not in listing["items"][0]
    image = client.get("/api/ai/photos/image", params={"key": datasum[0], "thumbnail": True}, headers=auth["admin"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    assert client.get("/api/ai/photos/image", params={"key": "../../etc/passwd"},
                      headers=auth["admin"]).status_code == 422
    assert client.get("/api/ai/photos/image", params={"key": f"archive/{MISSION}/B09_FAC1_E00_p0.5.jpg"},
                      headers=auth["admin"]).status_code == 404


def _run(tmp_path, name="full_inspection_20261204_101500_1", mission=MISSION, frames=None):
    run = tmp_path / "runs" / name
    (run / "inspection_frames").mkdir(parents=True)
    (run / "app_mission.json").write_text(json.dumps({"mission_id": mission}))
    for frame, accepted, data in frames or []:
        (run / "inspection_frames" / frame).write_bytes(data)
        (run / "inspection_frames" / frame.replace(".jpg", ".json")).write_text(json.dumps({
            "accepted": accepted, "phase": "initial", "image_sha256": hashlib.sha256(data).hexdigest(),
            "inspection_context": {"mission_target_references": {
                "building_ref": "SAADA-PREVIEW-42-B01", "facade_ref": "SAADA-PREVIEW-42-B01-FAC2"}}}))
    return run


def test_run_frames_only_accepted_and_fingerprinted(tmp_path, datasum):
    from app.ai import photos
    photos._run_cache.clear()
    good = _facade(5)
    run = _run(tmp_path, frames=[("f1.jpg", True, good), ("f2.jpg", False, good)])
    _run(tmp_path, name="full_inspection_20261204_101600_1", mission="not-a-mission")   # ignored
    (tmp_path / "runs" / "unrelated_dir").mkdir()                                       # ignored
    found = photos.run_photos()
    assert [p["name"] for p in found] == ["f1.jpg"]
    photo = found[0]
    assert photo["facade_ref"] == "SAADA-PREVIEW-42-B01-FAC2" and photo["apartment_association"] == "to_confirm"
    assert photos.resolve(photo["key"])["name"] == "f1.jpg"
    data, digest = photos.read_bytes(photo)
    assert data == good and digest == hashlib.sha256(good).hexdigest()
    assert "path" not in photos.public(photo)
    # A file that no longer matches its sidecar fingerprint is refused, never analysed.
    (run / "inspection_frames" / "f1.jpg").write_bytes(_facade(9))
    with pytest.raises(HTTPException) as info:
        photos.read_bytes(photo)
    assert info.value.status_code == 409
    with pytest.raises(HTTPException) as info:
        photos.resolve(f"run/{MISSION}/full_inspection_20261204_101500_1/missing.jpg")
    assert info.value.status_code == 404
    with pytest.raises(HTTPException) as info:
        photos.resolve("run/x/y/z.jpg")
    assert info.value.status_code == 422


def test_run_frame_outside_the_runs_root_is_refused(tmp_path, datasum):
    from app.ai import photos
    outside = tmp_path / "elsewhere.jpg"
    outside.write_bytes(_facade(1))
    with pytest.raises(HTTPException) as info:
        photos.read_bytes({"source": "run", "path": outside, "image_sha256": None})
    assert info.value.status_code == 404


def test_missing_runs_root_lists_nothing(tmp_path, datasum, monkeypatch):
    from app.ai import photos
    monkeypatch.setattr(settings, "simulator_runs_path", tmp_path / "absent")
    assert photos.run_photos() == []


def test_reasoning_is_opt_in_hidden_and_part_of_the_cache_identity():
    plain = GroqVisionProvider("k", "qwen/qwen3.8-27b")
    body = json.loads(plain._payload(b"jpeg", False))
    assert "reasoning_effort" not in body and plain.variant == "qwen/qwen3.8-27b"
    reasoning = GroqVisionProvider("k", "qwen/qwen3.8-27b", reasoning_effort="medium")
    body = json.loads(reasoning._payload(b"jpeg", False))
    assert body["reasoning_effort"] == "medium" and body["reasoning_format"] == "hidden"
    assert reasoning.variant == "qwen/qwen3.8-27b+reasoning-medium"
    assert cache_key("a" * 64, "groq", plain.variant, "standard") != cache_key("a" * 64, "groq", reasoning.variant, "standard")


def test_daily_token_ceiling_holds_tasks_until_the_next_day(client, auth, ai, datasum, monkeypatch):
    # Groq's free tier caps tokens per day (200 000): the local cap stops before it.
    monkeypatch.setattr(settings, "groq_max_daily_tokens", ai.request_cost)   # room for one request only
    client.post("/api/ai/jobs", json={"photo_keys": datasum[:2]}, headers=auth["admin"])
    drain(ai)
    with SessionLocal() as db:
        tasks = sorted(db.scalars(select(AiAnalysisTask)), key=lambda t: t.status)
    assert [t.status for t in tasks] == ["completed", "rate_limited"] and len(ai.provider.calls) == 1
    assert "GROQ_MAX_DAILY_TOKENS" in tasks[1].error and tasks[1].next_attempt_at is not None
    status = client.get("/api/ai/status", headers=auth["admin"]).json()
    assert status["limits"]["daily_tokens"] == ai.request_cost and status["quota"]["tokens_today"] == 860


def test_reference_sheet_is_sent_first_and_changes_the_cache_identity(tmp_path, monkeypatch):
    sheet = tmp_path / "sheet.jpg"
    sheet.write_bytes(_facade(3))
    monkeypatch.setattr(settings, "groq_reference_sheet_path", str(sheet))
    from app.ai.service import _reference_sheet
    provider = GroqVisionProvider("k", "m", reasoning_effort="medium", reference=_reference_sheet())
    content = json.loads(provider._payload(b"jpeg", False))["messages"][1]["content"]
    assert [c["type"] for c in content] == ["text", "image_url", "text", "image_url"]
    assert content[3]["image_url"]["url"].endswith(base64.b64encode(b"jpeg").decode())   # photo analysed = last image
    assert provider.variant.startswith("m+reasoning-medium+ref-")
    monkeypatch.setattr(settings, "groq_reference_sheet_path", str(tmp_path / "missing.jpg"))
    assert _reference_sheet() is None


def test_executor_url_must_be_http():
    from app.config import Settings
    with pytest.raises(ValidationError):
        Settings(simulator_executor_url="file:///etc/passwd")
    assert Settings(simulator_executor_url="http://executor:8765/").simulator_executor_url == "http://executor:8765"
