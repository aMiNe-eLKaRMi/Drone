"""ISS-39: read-only gallery of the historical campaign from a DataSum-like folder.

A temporary folder with the same layout as DataSum is used; the real DataSum
is never touched by the tests.
"""
import csv
import hashlib
import io
import json

from PIL import Image
from sqlalchemy import select

from app import archive_gallery
from app.config import settings
from app.database import SessionLocal
from app.models import Anomaly, Inspection

MISSION = "c880868e-7eb0-4d77-8a2b-c7fb931100ed"
OTHER = "11111111-2222-3333-4444-555555555555"


def _jpeg(colour):
    out = io.BytesIO()
    Image.new("RGB", (640, 480), colour).save(out, format="JPEG")
    return out.getvalue()


def _datasum(tmp_path, monkeypatch, tamper=False):
    root = tmp_path / "DataSum"
    (root / "metadata").mkdir(parents=True)
    rows = []
    specs = [("B01_FAC1_E00_p0.0625.jpg", MISSION, "full_inspection_20261125_165239_118789", "SAADA-PREVIEW-42-B01"),
             ("B13_FAC2_E01_p0.5.jpg", MISSION, "full_inspection_20261119_150536_29463", "SAADA-PREVIEW-42-B13"),
             ("B02_FAC1_E00_p0.25.jpg", OTHER, "full_inspection_20261101_000000_1", "SAADA-PREVIEW-42-B02")]
    for index, (name, mission, run, building) in enumerate(specs):
        image = _jpeg((40 * index, 90, 120))
        (root / name).write_bytes(image)
        facade, floor = name.split("_")[1], name.split("_")[2]
        key = json.dumps([building, f"{building}-{facade}", f"{building}-{floor}", float(name.split("_p")[1][:-4])])
        sidecar = {"request_id": f"initial_{index}", "phase": "initial", "stamp": 1000 + index,
                   "inspection_context": {"mission_id": f"appdrone_{mission}", "coverage_key": key,
                                          "mission_target_references": {
                                              "apartment_candidates": [f"{building}-{floor}-A01", f"{building}-{floor}-A02"],
                                              "apartment_association": "to_confirm"}}}
        (root / "metadata" / name.replace(".jpg", ".json")).write_text(json.dumps(sidecar))
        rows.append({"photo": name, "sidecar": f"metadata/{name.replace('.jpg', '.json')}", "coverage_key": key,
                     "building": building, "facade": f"{building}-{facade}", "floor": f"{building}-{floor}",
                     "point_sample": name.split("_p")[1][:-4], "apartment_association": "to_confirm",
                     "source_run": run, "request_id": f"initial_{index}",
                     "image_sha256": "0" * 64 if (tamper and index == 0) else hashlib.sha256(image).hexdigest(),
                     "pose_error_m": "0.05", "validation": "accepted_exposure_and_decoded_image",
                     "checkpoint_history": ""})
    with (root / "index.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    monkeypatch.setattr(settings, "simulator_datasum_path", root)
    archive_gallery._index_cache.clear()
    archive_gallery._thumbs.clear()
    return root, rows


def _snapshot(root):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


def test_archive_lists_only_the_missions_own_photos_and_is_admin_only(client, auth, tmp_path, monkeypatch):
    root, rows = _datasum(tmp_path, monkeypatch)
    before = _snapshot(root)
    for role in ("client", "tech"):
        assert client.get(f"/api/saada/missions/{MISSION}/archive", headers=auth[role]).status_code == 403
        assert client.get(f"/api/saada/missions/{MISSION}/archive/frames/{rows[0]['photo']}",
                          headers=auth[role]).status_code == 403
    response = client.get(f"/api/saada/missions/{MISSION}/archive", headers=auth["admin"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["read_only"] is True and body["source"] == "DataSum"
    assert body["total"] == 2 and body["mission_total"] == 2
    names = [item["name"] for item in body["items"]]
    assert "B02_FAC1_E00_p0.25.jpg" not in names            # sidecar names another mission
    first = body["items"][0]
    assert first["apartment_association"] == "to_confirm"   # never a single apartment invented
    assert first["building_ref"] == "SAADA-PREVIEW-42-B01"
    page = client.get(f"/api/saada/missions/{MISSION}/archive?offset=1&limit=1", headers=auth["admin"]).json()
    assert [i["name"] for i in page["items"]] == [names[1]]
    filtered = client.get(f"/api/saada/missions/{MISSION}/archive?building=SAADA-PREVIEW-42-B13",
                          headers=auth["admin"]).json()
    assert filtered["total"] == 1 and filtered["mission_total"] == 2
    assert _snapshot(root) == before                          # DataSum untouched


def test_archive_frames_are_verified_and_thumbnails_are_not_written(client, auth, tmp_path, monkeypatch):
    root, rows = _datasum(tmp_path, monkeypatch)
    before = _snapshot(root)
    name = rows[0]["photo"]
    full = client.get(f"/api/saada/missions/{MISSION}/archive/frames/{name}", headers=auth["admin"])
    assert full.status_code == 200
    assert hashlib.sha256(full.content).hexdigest() == rows[0]["image_sha256"]
    thumb = client.get(f"/api/saada/missions/{MISSION}/archive/frames/{name}?thumbnail=true", headers=auth["admin"])
    assert thumb.status_code == 200 and len(thumb.content) < len(full.content)
    assert Image.open(io.BytesIO(thumb.content)).size[0] <= archive_gallery.THUMB_WIDTH
    # Another mission's photo, traversal and unknown names are refused.
    assert client.get(f"/api/saada/missions/{MISSION}/archive/frames/B02_FAC1_E00_p0.25.jpg",
                      headers=auth["admin"]).status_code == 404
    assert client.get(f"/api/saada/missions/{MISSION}/archive/frames/..%2Findex.csv",
                      headers=auth["admin"]).status_code in (404, 422)
    assert _snapshot(root) == before


def test_tampered_archive_photo_is_refused(client, auth, tmp_path, monkeypatch):
    root, rows = _datasum(tmp_path, monkeypatch, tamper=True)
    response = client.get(f"/api/saada/missions/{MISSION}/archive/frames/{rows[0]['photo']}", headers=auth["admin"])
    assert response.status_code == 409


def test_anomaly_is_linked_only_on_same_run_and_same_point(client, auth, tmp_path, monkeypatch):
    root, rows = _datasum(tmp_path, monkeypatch)
    with SessionLocal() as db:
        inspection = db.scalars(select(Inspection)).first()
        same = Anomaly(inspection_id=inspection.id, title="Bombement", category="Structure",
                       description="candidate", severity="medium", location="façade", status="to_review",
                       source="simulator", external_reference=f"{rows[1]['source_run']}:ANOM_001",
                       source_metadata={"mission_id": MISSION, "run_id": rows[1]["source_run"],
                                        "coverage_key": rows[1]["coverage_key"], "class_name": "bulge"})
        other_run = Anomaly(inspection_id=inspection.id, title="Fissure", category="Structure",
                            description="candidate", severity="medium", location="façade", status="to_review",
                            source="simulator", external_reference="full_inspection_20261120_000000_9:ANOM_002",
                            source_metadata={"mission_id": MISSION, "run_id": "full_inspection_20261120_000000_9",
                                             "coverage_key": rows[1]["coverage_key"], "class_name": "crack"})
        db.add_all([same, other_run])
        db.commit()
        same_id, other_id = same.id, other_run.id
    try:
        body = client.get(f"/api/saada/missions/{MISSION}/archive", headers=auth["admin"]).json()
        photo = next(i for i in body["items"] if i["name"] == rows[1]["photo"])
        assert [a["anomaly_id"] for a in photo["anomalies_same_run"]] == [same_id]
        assert [a["anomaly_id"] for a in photo["anomalies_other_runs"]] == [other_id]
        untouched = next(i for i in body["items"] if i["name"] == rows[0]["photo"])
        assert untouched["anomalies_same_run"] == [] and untouched["anomalies_other_runs"] == []
    finally:
        with SessionLocal() as db:
            for anomaly_id in (same_id, other_id):
                db.delete(db.get(Anomaly, anomaly_id))
            db.commit()


def test_campaign_subfolder_is_served_when_the_historical_root_is_empty(client, auth, tmp_path, monkeypatch):
    """The historical root may be gone: each exported campaign stays readable."""
    rows = _datasum(tmp_path, monkeypatch)
    root = archive_gallery._root()
    campaign = root / "campagne_globale_test"
    campaign.mkdir()
    for entry in list(root.iterdir()):
        if entry != campaign:
            entry.rename(campaign / entry.name)
    archive_gallery._index_cache.clear()
    before = _snapshot(root)
    body = client.get(f"/api/saada/missions/{MISSION}/archive", headers=auth["admin"]).json()
    assert body["available"] is True and body["items"]
    assert all("archive" not in item for item in body["items"])
    name = body["items"][0]["name"]
    assert client.get(f"/api/saada/missions/{MISSION}/archive/frames/{name}", headers=auth["admin"]).status_code == 200
    assert _snapshot(root) == before
    assert rows


def test_same_photo_name_in_two_campaigns_never_mixes_missions(client, auth, tmp_path, monkeypatch):
    import shutil
    _datasum(tmp_path, monkeypatch)
    root = archive_gallery._root()
    other_mission = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    other = root / "campagne_autre"
    shutil.copytree(root, tmp_path / "copy")
    shutil.move(str(tmp_path / "copy"), other)
    for sidecar in other.rglob("*.json"):
        sidecar.write_text(sidecar.read_text().replace(MISSION, other_mission))
    archive_gallery._index_cache.clear()
    for mission, folder in ((MISSION, root), (other_mission, other)):
        items = client.get(f"/api/saada/missions/{mission}/archive", headers=auth["admin"]).json()["items"]
        assert items
        assert archive_gallery._photo(mission, items[0]["name"])["archive"] == folder


def test_absent_historical_photos_are_reported_unavailable(client, auth, tmp_path, monkeypatch):
    monkeypatch.setattr(archive_gallery.settings, "simulator_datasum_path", tmp_path / "absent")
    archive_gallery._index_cache.clear()
    body = client.get(f"/api/saada/missions/{MISSION}/archive", headers=auth["admin"]).json()
    assert body["available"] is False and body["items"] == []
