from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .access import owned_ids, scoped_query
from .models import (
    Apartment,
    Attachment,
    Building,
    ClientApartment,
    Comment,
    Inspection,
    Purchase,
    StatusChange,
    User,
    CaseEvent,
    ReopenRequest,
    ResolutionDecision,
)


def user_data(user: User):
    return {
        k: getattr(user, k)
        for k in (
            "id",
            "name",
            "email",
            "role",
            "phone",
            "specialty",
            "active",
            "activated",
            "created_at",
        )
    }


from .nomenclature import building_label


def serialize(db: Session, kind: str, obj, viewer: User):
    if kind == "users":
        return user_data(obj)
    data = {column.name: getattr(obj, column.name) for column in obj.__table__.columns}
    if kind == "email-deliveries":
        data.pop("encrypted_link", None)
        data["email"] = obj.user.email
        data["title"] = (
            ("Activation" if obj.purpose == "activation" else "Réinitialisation")
            + " — "
            + obj.user.email
        )
    if hasattr(obj, "zone"):
        data["zone_name"] = obj.zone.name if obj.zone else None
    if hasattr(obj, "next_actor_id"):
        person = db.get(User, obj.next_actor_id) if obj.next_actor_id else None
        data["next_actor_name"] = person.name if person else None
        if (
            viewer.role == "client"
            and person
            and person.role == "client"
            and person.id != viewer.id
        ):
            data["next_actor_name"] = "Un résident concerné"
            data["next_actor_id"] = None
    if hasattr(obj, "assignee_id"):
        person = db.get(User, obj.assignee_id) if obj.assignee_id else None
        data["assignee_name"] = person.name if person else None
    if kind == "apartments":
        data["label"] = obj.code or obj.reference
        data.update(
            building_name=building_label(obj.building),
            residence_name=obj.building.residence.name,
            address=obj.building.residence.address,
            residence_id=obj.building.residence_id,
        )
        owner = db.scalar(
            select(Purchase).where(
                Purchase.apartment_id == obj.id, Purchase.ended_at.is_(None)
            )
        )
        data.update(
            owner_name=owner.client.name if owner else None,
            owner_id=owner.client_id if owner else None,
        )
    if kind == "zones":
        data.update(
            building_name=building_label(obj.building), residence_name=obj.building.residence.name
        )
    if kind == "buildings":
        data["label"] = building_label(obj)
        data["residence_name"] = obj.residence.name
        data["apartment_count"] = db.scalar(
            select(func.count())
            .select_from(Apartment)
            .where(Apartment.building_id == obj.id)
        )
    if kind == "residences":
        data["building_count"] = db.scalar(
            select(func.count())
            .select_from(Building)
            .where(Building.residence_id == obj.id)
        )
        data["apartment_count"] = db.scalar(
            select(func.count())
            .select_from(Apartment)
            .join(Building)
            .where(Building.residence_id == obj.id)
        )
    if kind == "purchases":
        data.update(
            client_name=obj.client.name,
            client_email=obj.client.email,
            apartment_reference=obj.apartment.reference,
            apartment_code=obj.apartment.code or obj.apartment.reference,
            residence_name=obj.apartment.building.residence.name,
        )
    if kind in {"inspections", "anomalies"}:
        allowed_ids = (
            set(db.scalars(owned_ids(viewer))) if viewer.role == "client" else None
        )
        apartments = [
            a for a in obj.apartments if allowed_ids is None or a.id in allowed_ids
        ]
        data.update(
            apartment_ids=[a.id for a in apartments],
            apartment_references=[a.reference for a in apartments],
            apartment_codes=[a.code or a.reference for a in apartments],
        )
    if kind in {"anomalies", "interventions"}:
        allowed = (
            set(db.scalars(owned_ids(viewer))) if viewer.role == "client" else None
        )
        data["recipient_apartment_ids"] = [
            a.id for a in obj.recipients if allowed is None or a.id in allowed
        ]
        data["recipient_apartment_codes"] = [
            a.code or a.reference for a in obj.recipients if allowed is None or a.id in allowed
        ]
        data["recipient_apartment_references"] = [
            a.reference for a in obj.recipients if allowed is None or a.id in allowed
        ]
    if kind == "inspections":
        data.update(
            building_name=building_label(obj.building),
            residence_name=obj.building.residence.name,
            responsible_name=obj.responsible.name,
        )
    if kind == "anomalies":
        data.update(
            inspection_reference=obj.inspection.reference,
            building_name=building_label(obj.inspection.building),
            residence_name=obj.inspection.building.residence.name,
            building_id=obj.inspection.building_id,
            inspection_published=obj.inspection.published,
            inspection_review_status=obj.inspection.review_status,
            inspection_responsible_id=obj.inspection.responsible_id,
        )
        data["evidence_attachments"] = [
            attachment_data(item)
            for item in db.scalars(select(Attachment).where(
                Attachment.anomaly_id==obj.id,
                (Attachment.visibility=="public" if viewer.role=="client" else True),
            ))
        ]
        if viewer.role == "admin":
            data["apartment_clients"] = []
            for apartment in obj.apartments:
                client_ids=set(db.scalars(select(ClientApartment.client_id).where(
                    ClientApartment.apartment_id==apartment.id)).all())
                client_ids.update(db.scalars(select(Purchase.client_id).where(
                    Purchase.apartment_id==apartment.id,Purchase.ended_at.is_(None))).all())
                clients=db.scalars(select(User).where(User.id.in_(client_ids)).order_by(User.name)).all() if client_ids else []
                data["apartment_clients"].append({"apartment_reference":apartment.reference,"apartment_code":apartment.code or apartment.reference,
                    "clients":[{"id":client.id,"name":client.name} for client in clients]})
    if kind == "tickets":
        building = obj.apartment.building if obj.apartment else obj.zone.building
        data.update(
            client_name=obj.client.name,
            apartment_reference=(
                obj.apartment.reference if obj.apartment else "Parties communes"
            ),
            apartment_code=(
                (obj.apartment.code or obj.apartment.reference) if obj.apartment else "Parties communes"
            ),
            building_name=building_label(building),
            residence_name=building.residence.name,
            building_id=building.id,
            address=building.residence.address,
        )
    if kind == "interventions":
        data.update(
            technician_name=obj.technician.name if obj.technician else None,
            apartment_reference=(
                obj.apartment.reference if obj.apartment else "Parties communes"
            ),
            apartment_code=(
                (obj.apartment.code or obj.apartment.reference) if obj.apartment else "Parties communes"
            ),
            building_name=building_label(obj.building),
            residence_name=obj.building.residence.name,
            address=obj.building.residence.address,
        )
    if kind == "reports":
        data.pop("snapshot", None)
        frozen = obj.snapshot.get("inspection", {})
        data.update(
            reference=f"RAP-{frozen.get('reference',obj.inspection.reference)}-V{obj.version}",
            title=frozen.get("title", obj.inspection.title),
            residence_name=frozen.get("residence_name", ""),
            published=obj.inspection.published,
            scheduled_date=frozen.get("scheduled_date"),
            author_name=obj.snapshot.get("author_name", ""),
            legacy=obj.snapshot.get("legacy", False),
        )
    if kind == "reopens":
        from .business import reopen_parent

        pk, pid = reopen_parent(obj)
        origin = db.get(__import__("app.access", fromlist=["MODELS"]).MODELS[pk], pid)
        data.update(
            title=obj.reference,
            client_name=obj.client.name,
            parent_kind=pk,
            parent_id=pid,
            parent_title=getattr(origin, "title", ""),
        )
        if pk == "interventions":
            data.update(
                building_id=origin.building_id,
                apartment_id=origin.apartment_id,
                zone_id=origin.zone_id,
                ticket_id=origin.ticket_id,
                anomaly_id=origin.anomaly_id,
            )
        elif pk == "tickets":
            data.update(
                building_id=(
                    origin.apartment.building_id
                    if origin.apartment
                    else origin.zone.building_id
                ),
                apartment_id=origin.apartment_id,
                zone_id=origin.zone_id,
            )
        else:
            data.update(
                building_id=origin.inspection.building_id,
                apartment_id=(
                    origin.apartments[0].id if len(origin.apartments) == 1 else None
                ),
                zone_id=origin.zone_id,
            )
        person = db.get(User, obj.decided_by_id) if obj.decided_by_id else None
        data["decided_by_name"] = person.name if person else None
    if kind == "audit":
        data["actor_name"] = obj.actor.name if obj.actor else "Système"
    return data


def file_available(attachment: Attachment) -> bool:
    """A-16: some historical attachments lost their file (RI-03). The record is
    kept as it is (nothing is recreated); clients use this flag to show
    « fichier indisponible » instead of requesting a missing file."""
    from .config import settings
    key = attachment.storage_key or ""
    return bool(key) and "/" not in key and (settings.storage_path / key).is_file()


def attachment_data(attachment: Attachment):
    return {"file_available": file_available(attachment)} | {
        k: getattr(attachment, k)
        for k in (
            "id",
            "filename",
            "content_type",
            "size",
            "phase",
            "include_in_report",
            "visibility",
            "source_metadata",
            "comment_id",
            "created_at",
        )
    }


def detail(db: Session, kind: str, obj, viewer: User):
    data = serialize(db, kind, obj, viewer)
    fields = {
        "apartments": "apartment_id",
        "inspections": "inspection_id",
        "anomalies": "anomaly_id",
        "tickets": "ticket_id",
        "interventions": "intervention_id",
        "reopens": "reopen_id",
    }
    if kind in fields:
        field = fields[kind]
        data["attachments"] = [
            attachment_data(a)
            for a in db.scalars(
                select(Attachment).where(
                    getattr(Attachment, field) == obj.id,
                    (
                        Attachment.visibility == "public"
                        if viewer.role == "client"
                        else True
                    ),
                )
            )
        ]
    if kind in {"tickets", "interventions"}:
        field = "ticket_id" if kind == "tickets" else "intervention_id"
        comments = db.scalars(
            select(Comment)
            .where(getattr(Comment, field) == obj.id)
            .order_by(Comment.created_at)
        )
        data["comments"] = [
            dict(
                id=c.id,
                body=c.body,
                author_name=c.author.name,
                author_role=c.author.role,
                created_at=c.created_at,
                visibility=c.visibility,
            )
            for c in comments
            if viewer.role != "client"
            or c.visibility == "public"
            and (c.author.role != "client" or c.author_id == viewer.id)
        ]
    if kind == "interventions":
        data["history"] = [
            dict(
                id=s.id,
                previous_status=s.previous_status,
                new_status=s.new_status,
                actor_name=s.actor.name,
                created_at=s.created_at,
            )
            for s in db.scalars(
                select(StatusChange)
                .where(StatusChange.intervention_id == obj.id)
                .order_by(StatusChange.created_at)
            )
        ]
    related = {
        "apartments": ("purchases", "inspections", "tickets", "interventions"),
        "inspections": ("anomalies", "reports"),
        "anomalies": ("interventions",),
        "tickets": ("interventions",),
    }
    related_kinds = related.get(kind, ())
    if viewer.role == "technician":
        related_kinds = tuple(
            k
            for k in related_kinds
            if k == "interventions" or kind == "inspections" and k == "anomalies"
        )
    for related_kind in related_kinds:
        q = scoped_query(related_kind, viewer)
        model = q.column_descriptions[0]["entity"]
        if kind == "apartments" and related_kind == "inspections":
            q = q.where(Inspection.apartments.any(Apartment.id == obj.id))
        else:
            field = (
                "apartment_id"
                if kind == "apartments"
                else (
                    "inspection_id"
                    if kind == "inspections"
                    else "anomaly_id" if kind == "anomalies" else "ticket_id"
                )
            )
            q = q.where(getattr(model, field) == obj.id)
        data[related_kind] = [
            serialize(db, related_kind, row, viewer)
            for row in db.scalars(q.order_by(model.created_at.desc()))
        ]
    if kind in {"inspections", "tickets", "anomalies", "interventions", "reopens"}:
        events = db.scalars(
            select(CaseEvent)
            .where(CaseEvent.resource_type == kind, CaseEvent.resource_id == obj.id)
            .order_by(CaseEvent.created_at)
        )
        data["events"] = []
        for e in events:
            actor = db.get(User, e.actor_id) if e.actor_id else None
            if viewer.role == "client" and (
                e.visibility != "public"
                or actor
                and actor.role == "client"
                and actor.id != viewer.id
            ):
                continue
            data["events"].append(
                dict(
                    id=e.id,
                    action=e.action,
                    payload=e.payload,
                    visibility=e.visibility,
                    actor_name=actor.name if actor else "Système",
                    created_at=e.created_at,
                )
            )
    if kind in {"tickets", "anomalies"}:
        field = "ticket_id" if kind == "tickets" else "anomaly_id"
        decisions = db.scalars(
            select(ResolutionDecision)
            .where(getattr(ResolutionDecision, field) == obj.id)
            .order_by(ResolutionDecision.created_at)
        )
        data["resolution_decisions"] = [
            dict(
                id=r.id,
                decision=r.decision,
                reason=r.reason,
                actor_name=r.actor.name,
                created_at=r.created_at,
            )
            for r in decisions
            if viewer.role != "client"
            or r.actor.role != "client"
            or r.actor_id == viewer.id
        ]
    if kind in {"tickets", "anomalies", "interventions"}:
        field = {
            "tickets": "ticket_id",
            "anomalies": "anomaly_id",
            "interventions": "intervention_id",
        }[kind]
        data["reopens"] = [
            serialize(db, "reopens", r, viewer)
            for r in db.scalars(
                scoped_query("reopens", viewer).where(
                    getattr(ReopenRequest, field) == obj.id
                )
            )
        ]
    return data
