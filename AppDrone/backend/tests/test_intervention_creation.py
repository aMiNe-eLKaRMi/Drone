"""Creating an intervention from a chosen validated inspection: candidates, scope, duplicates, permissions."""
from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import Notification, intervention_photos
from tests.test_inspection_hub import _future, _validate_all, make_mission


def _body(iid, photo, ids):
    return {"inspection_id": iid, "photo_ids": [photo], "technician_ids": [ids["user"]["amine"], ids["user"]["nora"]],
            "start": _future(48), "duration_minutes": 90}


def test_candidates_scope_validation_duplicates_and_permissions(client, auth, ids):
    iid = make_mission()["inspections"][0]
    defect = _validate_all(client, auth, iid)
    # Confirmed anomalies but inspection not validated: not a candidate, creation refused.
    assert iid not in [c["id"] for c in client.get("/api/hub/intervention-candidates", headers=auth["admin"]).json()]
    options = client.get(f"/api/hub/inspections/{iid}/intervention-options", headers=auth["admin"]).json()
    assert options["inspection"]["validated"] is False
    assert client.post("/api/hub/interventions", headers=auth["admin"], json=_body(iid, defect, ids)).status_code == 409
    assert client.post(f"/api/hub/inspections/{iid}/validate", headers=auth["admin"]).status_code == 200

    rows = client.get("/api/hub/intervention-candidates", headers=auth["admin"]).json()
    row = next(c for c in rows if c["id"] == iid)
    assert row["confirmed"] == 1 and row["available"] == 1 and row["state"] == "validated"
    assert [b["code"] for b in row["buildings"]] == ["A"]
    assert [a["code"] for a in row["apartments"]] == ["A01"]
    assert [c["name"] for c in row["clients"]] == ["Yasmine El Amrani"] and row["types"] == ["leakage"]
    options = client.get(f"/api/hub/inspections/{iid}/intervention-options", headers=auth["admin"]).json()
    assert options["inspection"]["validated"] is True and options["inspection"]["clients"] == row["clients"]

    # Only administrators choose inspections and create interventions.
    for who in ("client", "tech"):
        assert client.get("/api/hub/intervention-candidates", headers=auth[who]).status_code == 403
        assert client.post("/api/hub/interventions", headers=auth[who], json=_body(iid, defect, ids)).status_code == 403

    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(Notification))
    created = client.post("/api/hub/interventions", headers=auth["admin"], json=_body(iid, defect, ids))
    assert created.status_code == 201, created.text
    iv = created.json()
    assert iv["clients_notified"] == 1 and {t["id"] for t in iv["technicians"]} == {ids["user"]["amine"], ids["user"]["nora"]}
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Notification)) - before == 3
        notified = {n.user_id for n in db.scalars(select(Notification).where(Notification.resource_type == "interventions", Notification.resource_id == iv["id"]))}
        assert notified == {ids["user"]["yasmine"], ids["user"]["amine"], ids["user"]["nora"]}
        assert db.execute(select(intervention_photos.c.photo_id).where(
            intervention_photos.c.intervention_id == iv["id"])).scalars().all() == [defect]

    # Duplicate (double submission or second intervention on the same anomaly) refused.
    again = client.post("/api/hub/interventions", headers=auth["admin"], json=_body(iid, defect, ids))
    assert again.status_code == 409 and iv["reference"] in again.json()["detail"]
    row = next(c for c in client.get("/api/hub/intervention-candidates", headers=auth["admin"]).json() if c["id"] == iid)
    assert row["available"] == 0
    # Once cancelled, the anomaly becomes available again.
    cancel = client.post(f"/api/hub/interventions/{iv['id']}/status", headers=auth["admin"],
                         json={"action": "cancel", "reason": "Erreur de planification", "lock_version": iv["lock_version"]})
    assert cancel.status_code == 200, cancel.text
    row = next(c for c in client.get("/api/hub/intervention-candidates", headers=auth["admin"]).json() if c["id"] == iid)
    assert row["available"] == 1
