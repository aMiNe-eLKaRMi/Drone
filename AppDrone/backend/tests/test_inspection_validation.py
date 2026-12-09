"""Bulk validation per gallery, inspection validation and automatic reports."""
from io import BytesIO
from unittest import mock

from pypdf import PdfReader
from sqlalchemy import func, select

from app.database import SessionLocal
from app.hub import pdf as hub_pdf
from app.models import InspectionPhoto, PhotoClassificationEvent, Report
from tests.test_inspection_hub import make_mission, photos_of


def _propose(inspection_id):
    """Give the 4 photos a reference proposal: 2 presumed anomalies, 1 normal, 1 unknown."""
    names = photos_of(inspection_id)
    plan = {"BA_A01_I001.jpg": ("defect", ["crack", "leakage"]), "BA_F02_E01_I001.jpg": ("defect", ["corrosion"]),
            "BA_F02_E01_I002.jpg": ("no_defect", []), "BA_F02_E01_I003.jpg": ("to_review", [])}
    with SessionLocal() as db:
        for name, (status, types) in plan.items():
            photo = db.get(InspectionPhoto, names[name])
            photo.proposed_status, photo.proposed_types = status, types
        db.commit()
    return names


def _bulk(client, auth, iid, **body):
    return client.post(f"/api/hub/inspections/{iid}/photos/bulk", headers=auth["admin"], json=body)


def _gallery(client, auth, iid, gallery):
    detail = client.get(f"/api/hub/inspections/{iid}", headers=auth["admin"]).json()
    return [p["id"] for p in detail["photos"] if p["effective_status"] == gallery]


def test_bulk_confirm_keeps_each_photo_types_and_refuses_stale_selection(client, auth):
    iid = make_mission()["inspections"][0]
    names = _propose(iid)
    defects = _gallery(client, auth, iid, "defect")
    assert len(defects) == 2
    # Selection made in the « no_defect » gallery cannot touch presumed anomalies.
    assert _bulk(client, auth, iid, photo_ids=defects, decision="no_defect", gallery="no_defect").status_code == 409
    # keep_types only makes sense for an anomaly confirmation.
    assert _bulk(client, auth, iid, photo_ids=defects, decision="no_defect", gallery="defect", keep_types=True).status_code == 422
    r = _bulk(client, auth, iid, photo_ids=defects, decision="defect", gallery="defect", keep_types=True)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["updated"] == 2 and body["counts"]["confirmed_defects"] == 2
    types = {p["business_name"]: p["final_types"] for p in body["photos"]}
    assert types == {"BA_A01_I001.jpg": ["crack", "leakage"], "BA_F02_E01_I001.jpg": ["corrosion"]}
    # Double click: nothing changes, no new history event.
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(PhotoClassificationEvent))
    assert _bulk(client, auth, iid, photo_ids=defects, decision="defect", gallery="defect", keep_types=True).json()["updated"] == 0
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(PhotoClassificationEvent)) == before
        event = db.scalar(select(PhotoClassificationEvent).where(
            PhotoClassificationEvent.photo_id == names["BA_A01_I001.jpg"]))
        assert event.action == "anomaly_confirmed" and event.actor_id is not None
    # Unknown photos need an explicit classification; « normal » is never implied.
    unknown = _gallery(client, auth, iid, "to_review")
    assert _bulk(client, auth, iid, photo_ids=unknown, decision="no_defect").status_code == 422
    assert _bulk(client, auth, iid, photo_ids=unknown, decision="defect", gallery="to_review").status_code == 422
    r = _bulk(client, auth, iid, photo_ids=unknown, decision="defect", types=["bulge"], gallery="to_review")
    assert r.status_code == 200 and r.json()["photos"][0]["final_types"] == ["bulge"]
    # Technicians and clients cannot validate.
    assert client.post(f"/api/hub/inspections/{iid}/photos/bulk", headers=auth["tech"],
                       json={"photo_ids": unknown, "decision": "no_defect", "gallery": "defect"}).status_code == 403


def test_reset_returns_a_photo_to_not_validated_with_history(client, auth):
    iid = make_mission()["inspections"][0]
    names = _propose(iid)
    pid = names["BA_F02_E01_I002.jpg"]
    client.post(f"/api/hub/photos/{pid}/decision", headers=auth["admin"], json={"decision": "defect", "types": ["crack"]})
    r = client.post(f"/api/hub/photos/{pid}/decision", headers=auth["admin"], json={"decision": "reset"}).json()
    assert r["photo"]["validation_status"] == "not_validated" and r["photo"]["final_status"] is None
    assert r["photo"]["effective_status"] == "no_defect"  # back to the reference proposal
    history = client.get(f"/api/hub/photos/{pid}/history", headers=auth["admin"]).json()
    assert [h["action"] for h in history] == ["reset_to_unvalidated", "anomaly_declared"]


def _validate_everything(client, auth, iid):
    _bulk(client, auth, iid, photo_ids=_gallery(client, auth, iid, "defect"), decision="defect", gallery="defect", keep_types=True)
    _bulk(client, auth, iid, photo_ids=_gallery(client, auth, iid, "no_defect"), decision="no_defect", gallery="no_defect")
    unknown = _gallery(client, auth, iid, "to_review")
    if unknown:
        _bulk(client, auth, iid, photo_ids=unknown, decision="no_defect", gallery="to_review")


def test_inspection_validation_generates_one_report_then_versions(client, auth):
    iid = make_mission()["inspections"][0]
    names = _propose(iid)
    validate = f"/api/hub/inspections/{iid}/validate"
    # Blocked while photographs remain not validated.
    blocked = client.post(validate, headers=auth["admin"])
    assert blocked.status_code == 409 and "non validées" in blocked.json()["detail"]
    _validate_everything(client, auth, iid)
    detail = client.get(f"/api/hub/inspections/{iid}", headers=auth["admin"]).json()
    assert detail["validation_state"] == "ready"
    first = client.post(validate, headers=auth["admin"])
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True and first.json()["report"]["status"] == "generated"
    # Double click / reload: same report, no duplicate.
    again = client.post(validate, headers=auth["admin"]).json()
    assert again["created"] is False and again["report"]["id"] == first.json()["report"]["id"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Report).where(Report.inspection_id == iid)) == 1
    detail = client.get(f"/api/hub/inspections/{iid}", headers=auth["admin"]).json()
    assert detail["validation_state"] == "validated" and detail["validated_by"] and detail["validated_at"]
    # The report is listed for the administrator, not visible to the client before publication.
    listing = client.get("/api/hub/reports", headers=auth["admin"]).json()
    row = next(r for r in listing if r["id"] == first.json()["report"]["id"])
    assert row["inspection"]["id"] == iid and row["anomalies"] == 2 and row["can_publish"] and row["version"] == 1
    assert client.get("/api/hub/reports", headers=auth["client"]).status_code == 403
    assert client.get("/api/hub/reports", headers=auth["tech"]).status_code == 403
    assert client.get(f"/api/hub/reports/{row['id']}/pdf", headers=auth["client"]).status_code == 404
    pdf_text = " ".join(p.extract_text() for p in PdfReader(BytesIO(
        client.get(f"/api/hub/reports/{row['id']}/pdf", headers=auth["admin"]).content)).pages)
    assert "BA_A01_I001" in pdf_text and "Fissure" in pdf_text and "Localisation des anomalies" in pdf_text
    # Publish from the reports page.
    published = client.post(f"/api/hub/reports/{row['id']}/publish", headers=auth["admin"])
    assert published.status_code == 200 and published.json()["recipients"] == 1
    assert client.post(f"/api/hub/reports/{row['id']}/publish", headers=auth["admin"]).status_code == 409
    assert client.get(f"/api/hub/reports/{row['id']}/pdf", headers=auth["client"]).status_code == 200
    # Modify a validated inspection: the report is flagged, a new validation makes V2.
    client.post(f"/api/hub/photos/{names["BA_F02_E01_I002.jpg"]}/decision", headers=auth["admin"],
                json={"decision": "defect", "types": ["crack"]})
    listing = client.get("/api/hub/reports", headers=auth["admin"]).json()
    assert next(r for r in listing if r["id"] == row["id"])["status"] == "outdated"
    assert client.get(f"/api/hub/inspections/{iid}", headers=auth["admin"]).json()["validation_state"] == "ready"
    second = client.post(validate, headers=auth["admin"]).json()
    assert second["created"] and second["report"]["version"] == 2 and second["report"]["anomalies"] == 3
    # V1 stays published and available; the client does not see the unpublished V2.
    client_detail = client.get(f"/api/hub/inspections/{iid}", headers=auth["client"]).json()
    assert [r["version"] for r in client_detail["reports"]] == [1]


def test_pdf_failure_keeps_validations_and_records_no_report(client, auth):
    iid = make_mission()["inspections"][0]
    _propose(iid)
    _validate_everything(client, auth, iid)
    with mock.patch.object(hub_pdf, "render", side_effect=RuntimeError("disque plein")):
        failed = client.post(f"/api/hub/inspections/{iid}/validate", headers=auth["admin"])
    assert failed.status_code == 500 and "Réessayez" in failed.json()["detail"]
    detail = client.get(f"/api/hub/inspections/{iid}", headers=auth["admin"]).json()
    assert detail["counts"]["validated"] == detail["counts"]["total"] == 4
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Report).where(Report.inspection_id == iid)) == 0
    assert client.post(f"/api/hub/inspections/{iid}/validate", headers=auth["admin"]).status_code == 200


def test_pdf_grid_uses_two_or_three_columns_and_skips_normal_photos(client, auth):
    iid = make_mission()["inspections"][0]
    _propose(iid)
    _validate_everything(client, auth, iid)
    with SessionLocal() as db:
        from app.hub.inspections import common
        from app.models import Inspection, User
        inspection = db.get(Inspection, iid)
        admin = db.scalar(select(User).where(User.role == "admin"))
        snapshot = hub_pdf.freeze(db, inspection, admin)
        assert common is not None
    s = hub_pdf._styles()
    few = snapshot["anomalies"][:2]
    many = (snapshot["anomalies"] * 4)[:7]
    assert hub_pdf._photo_grid(few, 17.8 * hub_pdf.cm, s)[1] == 2
    rows, cols = hub_pdf._photo_grid(many, 17.8 * hub_pdf.cm, s)
    assert cols == 3 and len(rows) == 3 and len(rows[-1]._cellvalues[0]) == 3
    # Normal photographs are counted, never reproduced.
    assert len(snapshot["anomalies"]) == 2 and len(snapshot["photos"]) == 4
    empty = dict(snapshot, anomalies=[])
    text = " ".join(p.extract_text() for p in PdfReader(BytesIO(hub_pdf.render(empty, 1, None))).pages)
    assert "Aucune anomalie confirmée" in text
