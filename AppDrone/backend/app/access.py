"""Shared resource authorization, including common areas, report versions and files."""

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session
from .models import (
    Apartment,
    Anomaly,
    AuditLog,
    Building,
    Inspection,
    Intervention,
    Notification,
    Purchase,
    Report,
    Residence,
    Ticket,
    User,
    Zone,
    ReopenRequest,
    ReportRecipient,
    ReportApartmentRecipient,
    ClientApartment,
    EmailDelivery,
    inspection_apartments,
    intervention_recipients,
)

MODELS = {
    "users": User,
    "residences": Residence,
    "buildings": Building,
    "zones": Zone,
    "apartments": Apartment,
    "purchases": Purchase,
    "inspections": Inspection,
    "anomalies": Anomaly,
    "tickets": Ticket,
    "interventions": Intervention,
    "reports": Report,
    "notifications": Notification,
    "audit": AuditLog,
    "reopens": ReopenRequest,
    "email-deliveries": EmailDelivery,
}


def owned_ids(user):
    return select(Purchase.apartment_id).where(
        Purchase.client_id == user.id, Purchase.ended_at.is_(None)
    ).union(select(ClientApartment.apartment_id).where(ClientApartment.client_id == user.id))


def owned_buildings(user):
    return select(Apartment.building_id).where(Apartment.id.in_(owned_ids(user)))


def scoped_query(kind, user):
    model = MODELS.get(kind)
    if model is None:
        raise HTTPException(404, "Ressource introuvable.")
    q = select(model)
    if kind == "notifications":
        q = q.where(Notification.user_id == user.id)
        if user.role == "client":
            q = q.where(
                or_(
                    Notification.apartment_id.is_(None),
                    Notification.apartment_id.in_(owned_ids(user)),
                ),
                or_(
                    Notification.building_id.is_(None),
                    Notification.building_id.in_(owned_buildings(user)),
                ),
            )
        return q
    if user.role == "admin":
        return q
    if kind == "reopens":
        visible = or_(
            (
                ReopenRequest.id.in_(
                    select(Intervention.reopen_request_id).where(
                        Intervention.technician_id == user.id
                    )
                )
                if user.role == "technician"
                else False
            ),
            (
                ReopenRequest.ticket_id.in_(
                    scoped_query("tickets", user).with_only_columns(Ticket.id)
                )
                if user.role == "client"
                else False
            ),
            ReopenRequest.anomaly_id.in_(
                scoped_query("anomalies", user).with_only_columns(Anomaly.id)
            ),
            ReopenRequest.intervention_id.in_(
                scoped_query("interventions", user).with_only_columns(Intervention.id)
            ),
        )
        return (
            q.where(visible, ReopenRequest.client_id == user.id)
            if user.role == "client"
            else q.where(visible)
        )
    if user.role == "technician":
        assignments = select(Intervention.id).where(
            Intervention.technician_id == user.id
        )
        inspected = select(Inspection.id).where(Inspection.responsible_id == user.id)
        building_ids = (
            select(Intervention.building_id)
            .where(Intervention.technician_id == user.id)
            .union(
                select(Inspection.building_id).where(
                    Inspection.responsible_id == user.id
                )
            )
        )
        if kind == "tickets":
            return q.where(
                or_(
                    Ticket.assignee_id == user.id,
                    Ticket.id.in_(
                        select(Intervention.ticket_id).where(
                            Intervention.technician_id == user.id
                        )
                    ),
                )
            )
        if kind == "inspections":
            return q.where(Inspection.responsible_id == user.id)
        if kind == "anomalies":
            return q.where(
                or_(
                    Anomaly.assignee_id == user.id,
                    Anomaly.inspection_id.in_(inspected),
                    Anomaly.id.in_(
                        select(Intervention.anomaly_id).where(
                            Intervention.id.in_(assignments)
                        )
                    ),
                )
            )
        if kind == "interventions":
            return q.where(Intervention.technician_id == user.id)
        if kind == "apartments":
            ids = (
                select(inspection_apartments.c.apartment_id)
                .where(inspection_apartments.c.inspection_id.in_(inspected))
                .union(
                    select(intervention_recipients.c.apartment_id).where(
                        intervention_recipients.c.intervention_id.in_(assignments)
                    ),
                    select(Intervention.apartment_id).where(
                        Intervention.id.in_(assignments)
                    ),
                )
            )
            return q.where(Apartment.id.in_(ids))
        if kind == "zones":
            return q.where(Zone.building_id.in_(building_ids))
        if kind == "buildings":
            return q.where(Building.id.in_(building_ids))
        if kind == "residences":
            return q.where(
                Residence.id.in_(
                    select(Building.residence_id).where(Building.id.in_(building_ids))
                )
            )
        raise HTTPException(403, "Accès réservé à l’administrateur.")
    owned = owned_ids(user)
    if kind == "apartments":
        return q.where(Apartment.id.in_(owned))
    if kind == "zones":
        return q.where(Zone.building_id.in_(owned_buildings(user)))
    if kind == "buildings":
        return q.where(Building.id.in_(owned_buildings(user)))
    if kind == "residences":
        return q.where(
            Residence.id.in_(
                select(Building.residence_id).where(
                    Building.id.in_(owned_buildings(user))
                )
            )
        )
    if kind == "purchases":
        return q.where(Purchase.client_id == user.id)
    if kind == "inspections":
        return q.where(
            Inspection.published.is_(True),
            Inspection.apartments.any(Apartment.id.in_(owned)),
        )
    if kind == "anomalies":
        return q.where(
            Anomaly.inspection.has(Inspection.published.is_(True)),
            Anomaly.recipients.any(Apartment.id.in_(owned)),
        )
    if kind == "tickets":
        return q.where(
            Ticket.client_id == user.id,
            or_(
                Ticket.apartment_id.in_(owned),
                and_(
                    Ticket.apartment_id.is_(None),
                    Ticket.zone.has(Zone.building_id.in_(owned_buildings(user))),
                ),
            ),
        )
    if kind == "interventions":
        target = or_(
            Intervention.apartment_id.in_(owned),
            Intervention.recipients.any(Apartment.id.in_(owned)),
        )
        origin = and_(
            or_(
                Intervention.ticket_id.is_(None),
                Intervention.ticket.has(Ticket.client_id == user.id),
            ),
            or_(
                Intervention.anomaly_id.is_(None),
                Intervention.anomaly.has(
                    and_(
                        Anomaly.inspection.has(Inspection.published.is_(True)),
                        Anomaly.recipients.any(Apartment.id.in_(owned)),
                    )
                ),
            ),
        )
        return q.where(target, origin)
    if kind == "reports":
        current_purchases = select(Purchase.id).where(
            Purchase.client_id == user.id, Purchase.ended_at.is_(None)
        )
        return q.where(
            Report.status == "published",
            Report.inspection.has(Inspection.published.is_(True)),
            or_(
                Report.recipients.any(and_(ReportRecipient.client_id == user.id, ReportRecipient.purchase_id.in_(current_purchases))),
                Report.id.in_(select(ReportApartmentRecipient.report_id).join(ClientApartment, and_(ClientApartment.client_id==ReportApartmentRecipient.client_id,ClientApartment.apartment_id==ReportApartmentRecipient.apartment_id)).where(ReportApartmentRecipient.client_id==user.id)),
            ),
        )
    raise HTTPException(403, "Cette ressource n’est pas accessible.")


def accessible(db: Session, kind: str, record_id: int, user: User):
    query = scoped_query(kind, user)
    obj = db.scalar(query.where(MODELS[kind].id == record_id))
    if obj is None:
        raise HTTPException(404, "Ressource introuvable ou non accessible.")
    return obj


def attachment_parent(attachment):
    for kind, field in (
        ("apartments", "apartment_id"),
        ("inspections", "inspection_id"),
        ("anomalies", "anomaly_id"),
        ("tickets", "ticket_id"),
        ("interventions", "intervention_id"),
        ("reopens", "reopen_id"),
    ):
        if getattr(attachment, field):
            return kind, getattr(attachment, field)
    raise HTTPException(404, "Pièce jointe introuvable.")


def inspection_writable(inspection, user):
    if inspection.published:
        raise HTTPException(409, "Retirez la publication avant toute modification.")
    if inspection.review_status in {"submitted", "approved"}:
        raise HTTPException(
            409,
            "Le dossier est soumis ou validé. L’administrateur doit demander des corrections avant modification.",
        )
    if (
        user.role == "admin"
        or user.role == "technician"
        and inspection.responsible_id == user.id
    ):
        return
    raise HTTPException(
        403,
        "Seul le responsable affecté ou l’administrateur peut renseigner cette inspection.",
    )


def require_write(kind, obj, user):
    if kind == "inspections":
        return inspection_writable(obj, user)
    if kind == "anomalies":
        return inspection_writable(obj.inspection, user)
    if user.role == "admin":
        return
    if (
        kind == "reopens"
        and user.role == "client"
        and obj.client_id == user.id
        and obj.status == "pending"
    ):
        return
    if (
        kind == "tickets"
        and user.role == "client"
        and obj.client_id == user.id
        and obj.status not in {"resolved", "rejected"}
    ):
        return
    if (
        kind == "interventions"
        and user.role == "technician"
        and obj.technician_id == user.id
        and obj.status not in {"completed", "closed", "cancelled"}
    ):
        return
    raise HTTPException(
        403, "Vous ne pouvez pas modifier cette ressource dans son état actuel."
    )


def accessible_attachment(db, attachment, user):
    if user.role == "client" and attachment.visibility != "public":
        raise HTTPException(404, "Pièce jointe introuvable.")
    return accessible(db, *attachment_parent(attachment), user)
