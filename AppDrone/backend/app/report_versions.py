"""Immutable publication content and private, content-addressed copies of selected photos."""

import hashlib
import json
from sqlalchemy import select, func, and_
from .config import settings
from .nomenclature import building_label
from .models import (
    Anomaly,
    Attachment,
    Intervention,
    Purchase,
    Report,
    ReportRecipient,
    ReportApartmentRecipient,
    ClientApartment,
    User,
    now,
)


def columns(obj, names):
    return {name: getattr(obj, name) for name in names}


def freeze_report(db, report):
    ins = report.inspection
    inspector = db.get(User, ins.responsible_id)
    snapshot = {
        "schema_version": 2,
        "legacy": False,
        "captured_at": now().isoformat(),
        "author_name": db.get(User, report.generated_by).name,
        "apartment_ids": [a.id for a in ins.apartments],
        "inspection": dict(
            **columns(
                ins,
                (
                    "id",
                    "reference",
                    "title",
                    "building_id",
                    "location",
                    "observations",
                    "conclusion",
                    "scheduled_date",
                    "completed_date",
                ),
            ),
            # ISS-46: client documents show « Bâtiment L », never the source
            # simulator identifier (« preview_B011 »).
            building_name=building_label(ins.building),
            residence_name=ins.building.residence.name,
            address=ins.building.residence.address,
            responsible_name=inspector.name,
            zone_name=ins.zone.name if ins.zone else ""
        ),
        "anomalies": [],
        "interventions": [],
        "photos": [],
    }
    anomalies = list(db.scalars(select(Anomaly).where(Anomaly.inspection_id == ins.id)))
    for a in anomalies:
        snapshot["anomalies"].append(
            dict(
                **columns(
                    a,
                    (
                        "id",
                        "title",
                        "category",
                        "description",
                        "severity",
                        "location",
                        "status",
                        "source",
                    ),
                ),
                apartment_ids=[p.id for p in a.apartments],
                apartment_codes={p.id: p.code or p.reference for p in a.apartments},
                recipient_apartment_ids=[p.id for p in a.recipients]
            )
        )
    work = list(
        db.scalars(
            select(Intervention).where(
                Intervention.anomaly_id.in_([a.id for a in anomalies])
            )
        )
    )
    for i in work:
        snapshot["interventions"].append(
            dict(
                **columns(
                    i,
                    ("id", "reference", "title", "description", "status", "anomaly_id"),
                ),
                recipient_apartment_ids=[a.id for a in i.recipients],
                private_client_id=i.ticket.client_id if i.ticket else None
            )
        )
    for a in db.scalars(
        select(Attachment).where(
            Attachment.include_in_report.is_(True),
            Attachment.visibility == "public",
            Attachment.content_type.like("image/%"),
        )
    ):
        scope = (
            "inspection"
            if a.inspection_id == ins.id
            else (
                "anomaly"
                if a.anomaly_id in [x.id for x in anomalies]
                else (
                    "intervention"
                    if a.intervention_id in [i.id for i in work]
                    else None
                )
            )
        )
        source = settings.storage_path / a.storage_key
        if not scope or not source.is_file():
            continue
        raw = source.read_bytes()
        key = "report-assets/" + hashlib.sha256(raw).hexdigest() + ".jpg"
        dest = settings.storage_path / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(raw)
        snapshot["photos"].append(
            dict(
                filename=a.filename,
                storage_key=key,
                scope=scope,
                parent_id=getattr(a, scope + "_id"),
            )
        )
    report.snapshot = json.loads(json.dumps(snapshot, default=str))
    for purchase in db.scalars(
        select(Purchase).where(
            Purchase.apartment_id.in_(snapshot["apartment_ids"]),
            Purchase.ended_at.is_(None),
        )
    ):
        report.recipients.append(
            ReportRecipient(
                purchase_id=purchase.id,
                apartment_id=purchase.apartment_id,
                client_id=purchase.client_id,
            )
        )
    existing = {(r.client_id, r.apartment_id) for r in report.recipients}
    for link in db.scalars(select(ClientApartment).where(ClientApartment.apartment_id.in_(snapshot["apartment_ids"]))):
        if (link.client_id, link.apartment_id) not in existing:
            db.add(ReportApartmentRecipient(report_id=report.id,apartment_id=link.apartment_id,client_id=link.client_id))
    return report


def publish_version(db, ins, actor):
    version = (
        db.scalar(
            select(func.max(Report.version)).where(Report.inspection_id == ins.id)
        )
        or 0
    ) + 1
    report = Report(inspection_id=ins.id, generated_by=actor.id, version=version)
    db.add(report)
    db.flush()
    freeze_report(db, report)
    return report


def visible_snapshot(db, report, viewer):
    # Both original recipient and unchanged purchase are required. A transfer never grants old reports.
    snapshot = json.loads(json.dumps(report.snapshot))
    if viewer.role != "client":
        return snapshot
    current = set(
        db.scalars(
            select(Purchase.id).where(
                Purchase.client_id == viewer.id, Purchase.ended_at.is_(None)
            )
        )
    )
    allowed = {
        r.apartment_id
        for r in report.recipients
        if r.client_id == viewer.id and r.purchase_id in current
    }
    allowed.update(db.scalars(select(ReportApartmentRecipient.apartment_id).join(ClientApartment, and_(ClientApartment.client_id==ReportApartmentRecipient.client_id,ClientApartment.apartment_id==ReportApartmentRecipient.apartment_id)).where(ReportApartmentRecipient.report_id==report.id,ReportApartmentRecipient.client_id==viewer.id)))
    snapshot["apartment_ids"] = [
        i for i in snapshot.get("apartment_ids", []) if i in allowed
    ]
    snapshot["anomalies"] = [
        a
        for a in snapshot.get("anomalies", [])
        if allowed.intersection(a["recipient_apartment_ids"])
    ]
    for anomaly in snapshot["anomalies"]:
        for field in ("apartment_ids", "recipient_apartment_ids"):
            anomaly[field] = [i for i in anomaly[field] if i in allowed]
        # Only the viewer's own units are named (JSON keys are strings once stored).
        anomaly["apartment_codes"] = {k: v for k, v in (anomaly.get("apartment_codes") or {}).items() if int(k) in allowed}
    aid = {a["id"] for a in snapshot["anomalies"]}
    snapshot["interventions"] = [
        i
        for i in snapshot.get("interventions", [])
        if i.get("anomaly_id") in aid
        and i.get("private_client_id") in (None, viewer.id)
        and allowed.intersection(i.get("recipient_apartment_ids", []))
    ]
    for work in snapshot["interventions"]:
        work["recipient_apartment_ids"] = [
            i for i in work["recipient_apartment_ids"] if i in allowed
        ]
    iid = {i["id"] for i in snapshot["interventions"]}
    snapshot["photos"] = [
        p
        for p in snapshot.get("photos", [])
        if p["scope"] == "inspection"
        or p["scope"] == "anomaly"
        and p["parent_id"] in aid
        or p["scope"] == "intervention"
        and p["parent_id"] in iid
    ]
    return snapshot
