"""Business inspections (gg0108): grouping, naming, validation, permissions,
reports and the intervention workflow."""
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.hub import naming
from app.hub.sync import sync_all
from app.models import (
    Apartment,
    Attachment,
    Building,
    Inspection,
    InspectionPhoto,
    Notification,
    PhotoClassificationEvent,
    SimulatorMission,
    User,
)


def _jpeg() -> bytes:
    out = BytesIO()
    Image.new("RGB", (64, 48), (120, 140, 160)).save(out, "JPEG")
    return out.getvalue()


def _child(db, mission_id, run_id, building, admin, photos):
    child = Inspection(reference=f"SIM-{uuid4().hex[:10]}", title="ancien titre", building_id=building.id,
                       target_type="building", responsible_id=admin.id, scheduled_date=date.today(),
                       status="completed", source="simulator", external_reference=f"simulator:{run_id}",
                       source_metadata={"mission_id": mission_id, "run_id": run_id, "mission_status": "MISSION_COMPLETE"})
    db.add(child)
    db.flush()
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    for name, meta in photos:
        key = uuid4().hex + ".jpg"
        (settings.storage_path / key).write_bytes(_jpeg())
        db.add(Attachment(inspection_id=child.id, uploader_id=admin.id, visibility="internal", filename=name,
                          storage_key=key, content_type="image/jpeg", size=10, source_metadata={"run_id": run_id, **meta}))
    return child


def make_mission(scope="buildings", two_missions=False):
    """Mission M1: 2 sorties (battery stop) on building A; optional M2 on the same building."""
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin"))
        building = db.scalar(select(Building).where(Building.code == "A").order_by(Building.id))
        a101 = db.scalar(select(Apartment).where(Apartment.reference == "A-101"))
        missions = []
        for n in range(2 if two_missions else 1):
            mid = str(uuid4())
            db.add(SimulatorMission(id=mid, idempotency_key=uuid4().hex, requested_by_id=admin.id, scope=scope,
                                    target_references=[], status="finished", plan={"inspection_points": 4}))
            facade = {"facade_ref": "SAADA-X-B01-FAC2", "floor_ref": "SAADA-X-B01-E01",
                      "apartment_association": "to_confirm", "coverage_key": ["b", "f", "e", 0.1]}
            exclusive = {"apartment_ref": a101.reference, "apartment_association": "exclusive",
                         "coverage_key": ["b", "f", "e", 0.2]}
            primary = {"apartment_ref": a101.reference, "apartment_association": "primary",
                       "facade_ref": "SAADA-X-B01-FAC2", "floor_ref": "SAADA-X-B01-E01", "coverage_key": ["b", "f", "e", 0.3]}
            _child(db, mid, f"full_inspection_20261201_10000{n}_1", building, admin,
                   [("initial_0000_1.jpg", facade), ("initial_0001_1.jpg", exclusive)])
            _child(db, mid, f"full_inspection_20261201_12000{n}_2", building, admin,
                   [("initial_0000_1.jpg", primary), ("initial_0001_1.jpg", facade)])
            missions.append(mid)
        db.commit()
        stats = sync_all(db)
        db.commit()
        parents = [db.scalar(select(Inspection).where(Inspection.mission_key == f"mission:{m}")).id for m in missions]
        return {"missions": missions, "inspections": parents, "stats": stats, "a101": a101.id}


def photos_of(inspection_id):
    with SessionLocal() as db:
        return {p.business_name: p.id for p in db.scalars(select(InspectionPhoto).where(
            InspectionPhoto.inspection_id == inspection_id))}


def test_sorties_of_one_mission_form_one_inspection_and_missions_stay_distinct(client, auth):
    made = make_mission(two_missions=True)
    assert len(set(made["inspections"])) == 2
    listing = client.get("/api/hub/inspections", headers=auth["admin"]).json()
    ids = {i["id"] for i in listing["items"]}
    assert set(made["inspections"]) <= ids
    detail = client.get(f"/api/hub/inspections/{made['inspections'][0]}", headers=auth["admin"]).json()
    assert detail["title"] == "Inspection par drone — Bâtiment A"
    assert [s["index"] for s in detail["sorties"]] == [1, 2]
    assert detail["photo_count"] == 4
    # Idempotent: a second sync creates nothing.
    with SessionLocal() as db:
        assert sync_all(db)["photos_created"] == 0
    # Former per-sortie rows resolve to the business inspection.
    with SessionLocal() as db:
        child = db.scalar(select(Inspection).where(Inspection.merged_into_id == made["inspections"][0]))
    redirected = client.get(f"/api/hub/inspections/{child.id}", headers=auth["admin"]).json()
    assert redirected["id"] == made["inspections"][0]


def test_business_names_never_guess_the_apartment(client, auth):
    made = make_mission()
    names = sorted(photos_of(made["inspections"][0]))
    # exclusive → apartment name; to_confirm and primary → facade name; numbering unique per location.
    assert names == ["BA_A01_I001.jpg", "BA_F02_E01_I001.jpg", "BA_F02_E01_I002.jpg", "BA_F02_E01_I003.jpg"]
    with SessionLocal() as db:
        photos = db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == made["inspections"][0])).all()
        assert all(p.validation_status == "not_validated" for p in photos)
        primary = next(p for p in photos if p.apartment_candidates)
        assert primary.apartment_id is None and primary.association_status == "uncertain"


def test_titles_follow_the_real_perimeter():
    class B:
        def __init__(self, i, code):
            self.id, self.code = i, code

    class A:
        def __init__(self, i, b, code):
            self.id, self.building_id, self.code = i, b, code

    a, h = B(1, "A"), B(8, "H")
    assert naming.inspection_title("buildings", [a, h], []) == "Inspection par drone — Bâtiments A & H"
    assert naming.inspection_title("apartments", [a], [A(1, 1, "A1")]) == \
        "Inspection par drone — Bâtiment A, appartement A01"
    assert naming.inspection_title("apartments", [h], [A(2, 8, "H2"), A(5, 8, "H5")]) == \
        "Inspection par drone — Bâtiment H, appartements A02 & A05"
    assert naming.inspection_title("apartments", [a, h], [A(1, 1, "A1"), A(3, 1, "A3"), A(2, 8, "H2")]) == \
        "Inspection par drone — Bâtiment A (A01, A03) & Bâtiment H (A02)"
    assert naming.inspection_title("residence", [a, h], []) == "Inspection par drone — Résidence Saada"
    assert naming.inspection_title("buildings", [B(i, chr(65 + i)) for i in range(16)], [], total_buildings=16) == \
        "Inspection par drone — Résidence Saada"


def test_dynamic_filters_only_offer_available_values(client, auth):
    made = make_mission()
    facets = client.get("/api/hub/inspections", headers=auth["admin"]).json()["facets"]
    assert [o["label"] for o in facets["building"] if o["value"]] and all("Bâtiment" in o["label"] for o in facets["building"])
    # Apartments offered: those of accessible inspections only (the mission's
    # certain photo, plus the apartments the seeded manual inspections concern).
    listed = client.get("/api/hub/inspections", headers=auth["admin"]).json()["items"]
    concerned = {a["id"] for i in listed for a in i["apartments"]} | {made["a101"]}
    offered = {o["value"] for o in facets["apartment"]}
    assert made["a101"] in offered and offered <= concerned
    assert [o["label"] for o in facets["facade"]] == ["A · Façade 2"]
    mission = made["inspections"][0]
    scoped = client.get(f"/api/hub/inspections?inspection={mission}", headers=auth["admin"]).json()
    assert [o["value"] for o in scoped["facets"]["apartment"]] == [made["a101"]]
    filtered = client.get(f"/api/hub/inspections?apartment={made['a101']}", headers=auth["admin"]).json()
    assert mission in [i["id"] for i in filtered["items"]]
    assert next(i for i in filtered["items"] if i["id"] == mission)["matching_photos"] == 1
    filtered = client.get(f"/api/hub/inspections?apartment={made['a101']}&inspection={mission}", headers=auth["admin"]).json()
    # Dependent filters: with the apartment selected only its floor remains.
    assert [o["value"] for o in filtered["facets"]["floor"]] == [1]
    empty = client.get("/api/hub/inspections?defect=crack", headers=auth["admin"]).json()
    assert empty["items"] == [] and empty["facets"]["defect"] == []


def test_validation_moves_photos_and_keeps_history(client, auth):
    made = make_mission()
    pid = photos_of(made["inspections"][0])["BA_A01_I001.jpg"]
    # Only an administrator validates.
    assert client.post(f"/api/hub/photos/{pid}/decision", headers=auth["tech"], json={"decision": "no_defect"}).status_code == 403
    assert client.post(f"/api/hub/photos/{pid}/decision", headers=auth["admin"], json={"decision": "defect"}).status_code == 422
    r = client.post(f"/api/hub/photos/{pid}/decision", headers=auth["admin"],
                    json={"decision": "defect", "types": ["crack", "corrosion"]}).json()
    assert r["photo"]["effective_status"] == "defect" and r["photo"]["validation_status"] == "validated"
    assert r["counts"]["validated"] == 1 and r["counts"]["defect"] == 1
    r = client.post(f"/api/hub/photos/{pid}/decision", headers=auth["admin"], json={"decision": "no_defect"}).json()
    assert r["photo"]["effective_status"] == "no_defect" and r["counts"]["defect"] == 0
    history = client.get(f"/api/hub/photos/{pid}/history", headers=auth["admin"]).json()
    assert [h["action"] for h in history] == ["anomaly_rejected", "anomaly_declared"]
    assert history[0]["previous"]["final_types"] == ["corrosion", "crack"]
    # Bulk validation is explicit and never confirms anomalies by itself.
    ids = list(photos_of(made["inspections"][0]).values())
    refused = client.post(f"/api/hub/inspections/{made['inspections'][0]}/photos/bulk", headers=auth["admin"],
                          json={"photo_ids": ids, "decision": "no_defect"})
    # A photograph « à examiner » is never made normal without an explicit choice.
    assert refused.status_code == 422
    url = f"/api/hub/inspections/{made['inspections'][0]}/photos/bulk"
    detail = client.get(f"/api/hub/inspections/{made['inspections'][0]}", headers=auth["admin"]).json()
    for gallery in ("no_defect", "to_review"):
        chosen = [p["id"] for p in detail["photos"] if p["effective_status"] == gallery]
        if chosen:
            r = client.post(url, headers=auth["admin"], json={"photo_ids": chosen, "decision": "no_defect", "gallery": gallery})
            assert r.status_code == 200, r.text
    bulk = client.post(url, headers=auth["admin"], json={"photo_ids": ids, "decision": "no_defect", "gallery": "no_defect"}).json()
    assert bulk["counts"]["validated"] == 4 and bulk["counts"]["confirmed_defects"] == 0
    # Re-sending the same decision changes nothing (double click).
    assert bulk["updated"] == 0 and bulk["unchanged"] == 4


def test_association_correction_renames_and_reference_file_untouched(client, auth):
    made = make_mission()
    names = photos_of(made["inspections"][0])
    pid = names["BA_F02_E01_I002.jpg"]
    before = settings.reference_defects_path.stat().st_mtime if settings.reference_defects_path.exists() else None
    r = client.post(f"/api/hub/photos/{pid}/association", headers=auth["admin"], json={"apartment_id": made["a101"]}).json()
    assert r["photo"]["business_name"] == "BA_A01_I002.jpg"
    with SessionLocal() as db:
        event = db.scalar(select(PhotoClassificationEvent).where(PhotoClassificationEvent.photo_id == pid))
        assert event.previous["business_name"] == "BA_F02_E01_I002.jpg"
    if before is not None:
        assert settings.reference_defects_path.stat().st_mtime == before


def _validate_all(client, auth, inspection_id, defect_name="BA_A01_I001.jpg"):
    photos = photos_of(inspection_id)
    detail = client.get(f"/api/hub/inspections/{inspection_id}", headers=auth["admin"]).json()
    for gallery in ("defect", "no_defect", "to_review"):
        chosen = [p["id"] for p in detail["photos"] if p["effective_status"] == gallery and p["business_name"] != defect_name]
        if chosen:
            r = client.post(f"/api/hub/inspections/{inspection_id}/photos/bulk", headers=auth["admin"],
                            json={"photo_ids": chosen, "decision": "no_defect", "gallery": gallery})
            assert r.status_code == 200, r.text
    client.post(f"/api/hub/photos/{photos[defect_name]}/decision", headers=auth["admin"],
                json={"decision": "defect", "types": ["leakage"]})
    return photos[defect_name]


def test_report_is_provisional_until_validated_then_versioned_and_client_scoped(client, auth):
    made = make_mission()
    iid = made["inspections"][0]
    preview = client.get(f"/api/hub/inspections/{iid}/report/preview", headers=auth["admin"])
    assert preview.status_code == 200
    assert "PROVISOIRE" in " ".join(p.extract_text() for p in PdfReader(BytesIO(preview.content)).pages)
    assert client.post(f"/api/hub/inspections/{iid}/report/publish", headers=auth["admin"]).status_code == 409
    assert client.get(f"/api/hub/inspections/{iid}", headers=auth["client"]).status_code == 404
    _validate_all(client, auth, iid)
    published = client.post(f"/api/hub/inspections/{iid}/report/publish", headers=auth["admin"])
    assert published.status_code == 201, published.text
    assert published.json()["version"] == 1
    # Same validations → no duplicate version.
    assert client.post(f"/api/hub/inspections/{iid}/report/publish", headers=auth["admin"]).status_code == 409
    # Yasmine owns A-101: she sees the inspection and only her validated photo.
    detail = client.get(f"/api/hub/inspections/{iid}", headers=auth["client"]).json()
    assert [p["business_name"] for p in detail["photos"]] == ["BA_A01_I001.jpg"]
    assert "proposed_status" not in detail["photos"][0]
    report_id = detail["reports"][0]["id"]
    text = " ".join(p.extract_text() for p in PdfReader(BytesIO(
        client.get(f"/api/hub/reports/{report_id}/pdf", headers=auth["client"]).content)).pages)
    assert "BA_A01_I001" in text and "Version personnelle" in text and "BA_F02" not in text
    # Mehdi has no apartment in this inspection.
    assert client.get(f"/api/hub/inspections/{iid}", headers=auth["other"]).status_code == 404
    assert client.get(f"/api/hub/reports/{report_id}/pdf", headers=auth["other"]).status_code == 404
    other_photo = photos_of(iid)["BA_F02_E01_I001.jpg"]
    assert client.get(f"/api/hub/photos/{other_photo}/image", headers=auth["client"]).status_code == 404
    with SessionLocal() as db:
        yasmine = db.scalar(select(User).where(User.email == "yasmine@residia.demo"))
        cats = {n.category for n in db.scalars(select(Notification).where(Notification.user_id == yasmine.id))}
    assert {"report_available", "inspection_published"} <= cats


def _future(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def test_intervention_workflow_postpone_reschedule_accept_start_complete(client, auth, ids):
    made = make_mission()
    iid = made["inspections"][0]
    defect = _validate_all(client, auth, iid)
    assert client.post(f"/api/hub/inspections/{iid}/validate", headers=auth["admin"]).status_code == 200
    # Legacy independent creation is closed.
    assert client.post("/api/interventions", headers=auth["admin"], json={
        "title": "Travaux indépendants", "building_id": ids["building"], "apartment_id": ids["apt"]["A-101"],
        "technician_id": ids["user"]["amine"], "scheduled_date": str(date.today()),
        "description": "Vérification et traitement de la zone concernée."}).status_code == 410
    options = client.get(f"/api/hub/inspections/{iid}/intervention-options", headers=auth["admin"]).json()
    assert [a["id"] for a in options["anomalies"]] == [defect]
    techs = [ids["user"]["amine"], ids["user"]["nora"]]
    created = client.post("/api/hub/interventions", headers=auth["admin"], json={
        "inspection_id": iid, "photo_ids": [defect], "technician_ids": techs, "start": _future(48),
        "duration_minutes": 120, "instructions": "Reprendre l’étanchéité."})
    assert created.status_code == 201, created.text
    iv = created.json()
    assert iv["status"] == "pending_confirmation" and iv["clients_notified"] == 1
    assert {t["id"] for t in iv["technicians"]} == set(techs)
    # Only Yasmine (A-101) is concerned; Mehdi sees nothing.
    assert client.get(f"/api/hub/interventions/{iv['id']}", headers=auth["other"]).status_code == 404
    assert client.post(f"/api/hub/interventions/{iv['id']}/respond", headers=auth["other"],
                       json={"response": "accept"}).status_code == 404
    # Starting is refused while the client has not confirmed.
    assert client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["tech"],
                       json={"action": "start", "lock_version": iv["lock_version"]}).status_code == 409
    asked = client.post(f"/api/hub/interventions/{iv['id']}/respond", headers=auth["client"],
                        json={"response": "postpone", "reason": "Absente ce jour-là", "proposed_start": _future(96)})
    assert asked.status_code == 200 and asked.json()["status"] == "postpone_requested"
    # The appointment itself did not move.
    assert asked.json()["start"] == iv["start"]
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin"))
        assert db.scalar(select(Notification).where(Notification.user_id == admin.id,
                                                    Notification.category == "postpone_requested"))
    detail = asked.json()
    # Stale version → conflict.
    assert client.post(f"/api/hub/interventions/{iv['id']}/reschedule", headers=auth["admin"], json={
        "start": _future(96), "duration_minutes": 90, "lock_version": detail["lock_version"] - 1}).status_code == 409
    moved = client.post(f"/api/hub/interventions/{iv['id']}/reschedule", headers=auth["admin"], json={
        "start": _future(96), "duration_minutes": 90, "reason": "Report demandé", "lock_version": detail["lock_version"]}).json()
    assert moved["status"] == "pending_confirmation"
    assert [s["active"] for s in moved["slots"]] == [True, False]
    assert moved["slots"][1]["responses"][0]["response"] == "postpone_requested"  # history kept
    assert moved["slots"][0]["responses"][0]["response"] == "pending"  # old answer not valid for the new slot
    accepted = client.post(f"/api/hub/interventions/{iv['id']}/respond", headers=auth["client"],
                           json={"response": "accept"}).json()
    assert accepted["status"] == "planned"
    # A technician not assigned cannot see it; Nora (assigned) can.
    started = client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["other_tech"],
                          json={"action": "start", "lock_version": accepted["lock_version"]})
    assert started.status_code == 200 and started.json()["status"] == "in_progress"
    done = client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["tech"],
                       json={"action": "complete", "lock_version": started.json()["lock_version"]}).json()
    assert done["status"] == "completed" and done["late"] is False
    assert [h["new"] for h in done["history"]][:2] == ["completed", "in_progress"]
    stats = client.get("/api/hub/technician/stats", headers=auth["tech"]).json()
    assert stats["statuses"]["completed"] >= 1
    assert client.get("/api/hub/technician/stats", headers=auth["admin"]).status_code == 403


def test_cancellation_needs_a_reason_and_notifies_everyone(client, auth, ids):
    made = make_mission()
    iid = made["inspections"][0]
    defect = _validate_all(client, auth, iid)
    assert client.post(f"/api/hub/inspections/{iid}/validate", headers=auth["admin"]).status_code == 200
    iv = client.post("/api/hub/interventions", headers=auth["admin"], json={
        "inspection_id": iid, "photo_ids": [defect], "technician_ids": [ids["user"]["amine"], ids["user"]["nora"]],
        "start": _future(24), "duration_minutes": 60}).json()
    bad = client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["tech"],
                      json={"action": "cancel", "reason": "", "lock_version": iv["lock_version"]})
    assert bad.status_code == 422
    ok = client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["tech"],
                     json={"action": "cancel", "reason": "Matériel indisponible", "lock_version": iv["lock_version"]}).json()
    assert ok["status"] == "cancelled" and ok["history"][0]["reason"] == "Matériel indisponible"
    with SessionLocal() as db:
        cats = {(n.user_id, n.category) for n in db.scalars(select(Notification).where(
            Notification.category == "intervention_cancelled"))}
    assert (ids["user"]["nora"], "intervention_cancelled") in cats
    assert (ids["user"]["yasmine"], "intervention_cancelled") in cats
    assert (ids["user"]["admin"], "intervention_cancelled") in cats
    # A cancelled intervention is never late and cannot restart.
    assert client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["tech"],
                       json={"action": "start", "lock_version": ok["lock_version"]}).status_code == 409


def test_client_associations_and_properties(client, auth, ids):
    client_id = ids["user"]["mehdi"]
    apt = ids["apt"]["D-404"]
    r = client.post(f"/api/hub/clients/{client_id}/apartments", headers=auth["admin"], json={"apartment_ids": [apt]})
    assert r.status_code == 200 and apt in r.json()["added"]
    props = client.get("/api/hub/me/properties", headers=auth["other"]).json()
    assert apt in {p["id"] for p in props}
    # Owned apartments (purchases) are never removed by this screen.
    r = client.post(f"/api/hub/clients/{client_id}/apartments", headers=auth["admin"], json={"apartment_ids": []}).json()
    assert apt in r["removed"] and r["apartments"]
    assert client.post(f"/api/hub/clients/{client_id}/apartments", headers=auth["client"],
                       json={"apartment_ids": [apt]}).status_code == 403
    found = client.get("/api/hub/apartments/search?q=A01", headers=auth["admin"]).json()
    assert found["items"] and found["buildings"]


def test_notifications_read_and_read_all(client, auth):
    make_mission()
    with SessionLocal() as db:
        tech = db.scalar(select(User).where(User.email == "amine@residia.demo"))
        db.add_all([Notification(user_id=tech.id, title=f"N{i}", body="b", category="intervention_assigned") for i in range(3)])
        db.commit()
    data = client.get("/api/hub/notifications", headers=auth["tech"]).json()
    assert data["unread"] >= 3
    client.post(f"/api/hub/notifications/{data['items'][0]['id']}/read", headers=auth["tech"])
    assert client.get("/api/hub/notifications", headers=auth["tech"]).json()["unread"] == data["unread"] - 1
    assert client.post(f"/api/hub/notifications/{data['items'][1]['id']}/read", headers=auth["client"]).status_code == 404
    client.post("/api/hub/notifications/read-all", headers=auth["tech"])
    assert client.get("/api/hub/notifications", headers=auth["tech"]).json()["unread"] == 0


def test_technician_and_client_cannot_reach_admin_hub_routes(client, auth):
    made = make_mission()
    iid = made["inspections"][0]
    for headers in (auth["tech"], auth["client"]):
        assert client.get(f"/api/hub/inspections/{iid}/report/preview", headers=headers).status_code == 403
        assert client.get(f"/api/hub/inspections/{iid}/sorties/1/video", headers=headers).status_code == 403
        assert client.get(f"/api/hub/inspections/{iid}/intervention-options", headers=headers).status_code == 403
    assert client.get("/api/hub/inspections", headers=auth["tech"]).status_code == 403
    assert client.get(f"/api/hub/inspections/{iid}", headers=auth["tech"]).status_code == 404


def test_images_thumbnails_downloads_and_sortie_videos(client, auth):
    made = make_mission()
    mission = made["inspections"][0]
    pid = photos_of(mission)["BA_A01_I001.jpg"]
    full = client.get(f"/api/hub/photos/{pid}/image", headers=auth["admin"])
    assert full.status_code == 200 and full.headers["content-type"] == "image/jpeg"
    assert "inline" in full.headers["content-disposition"] and "BA_A01_I001.jpg" in full.headers["content-disposition"]
    thumb = client.get(f"/api/hub/photos/{pid}/image?size=thumb&download=true", headers=auth["admin"])
    assert thumb.status_code == 200 and "attachment" in thumb.headers["content-disposition"]
    assert client.get(f"/api/hub/photos/{pid}/image?size=huge", headers=auth["admin"]).status_code == 422
    # Videos: admin only; unknown sortie → 404; a run without a recorded video → 409 with the reason.
    assert client.get(f"/api/hub/inspections/{mission}/sorties/1/video", headers=auth["tech"]).status_code == 403
    assert client.get(f"/api/hub/inspections/{mission}/sorties/9/video", headers=auth["admin"]).status_code == 404
    assert client.get(f"/api/hub/inspections/{mission}/sorties/1/video", headers=auth["admin"]).status_code in (404, 409)
    detail = client.get(f"/api/hub/inspections/{mission}", headers=auth["admin"]).json()
    assert [s["index"] for s in detail["sorties"]] == [1, 2] and all(s["video_state"] for s in detail["sorties"])
    # The association can be removed again (photo goes back to the façade name).
    r = client.post(f"/api/hub/photos/{pid}/association", headers=auth["admin"], json={"apartment_id": None}).json()
    assert r["photo"]["apartment_id"] is None
    assert r["photo"]["business_name"] != "BA_A01_I001.jpg" and r["photo"]["business_name"].startswith("BA_")
