import logging
import smtplib
from types import SimpleNamespace
from email.message import EmailMessage
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .models import (
    Apartment,
    AuditLog,
    Inspection,
    Intervention,
    Notification,
    Purchase,
    ClientApartment,
    StatusChange,
    User,
    now,
)

logger = logging.getLogger(__name__)


def audit(
    db: Session,
    actor: User | None,
    action: str,
    kind: str,
    record_id: int,
    detail: str = "",
):
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            resource_type=kind,
            resource_id=record_id,
            detail=detail,
        )
    )


def notify(
    db: Session,
    user_id: int,
    title: str,
    body: str,
    kind: str,
    record_id: int,
    apartment_id: int | None = None,
    building_id: int | None = None,
):
    db.add(
        Notification(
            user_id=user_id,
            title=title,
            body=body,
            resource_type=kind,
            resource_id=record_id,
            apartment_id=apartment_id,
            building_id=building_id,
        )
    )


def notify_admins(db: Session, title: str, body: str, kind: str, record_id: int):
    for admin in db.scalars(
        select(User).where(User.role == "admin", User.active.is_(True))
    ):
        notify(db, admin.id, title, body, kind, record_id)


def owners(db: Session, apartment_ids: list[int]):
    if not apartment_ids:
        return []
    rows = list(
        db.execute(
            select(Purchase).where(
                Purchase.apartment_id.in_(apartment_ids), Purchase.ended_at.is_(None)
            )
        )
    )
    associated = list(db.execute(select(ClientApartment).where(ClientApartment.apartment_id.in_(apartment_ids))))
    pairs = {(p.client_id, p.apartment_id) for (p,) in rows}
    pairs.update((p.client_id,p.apartment_id) for (p,) in associated)
    return [SimpleNamespace(client_id=client_id,apartment_id=apartment_id) for client_id,apartment_id in sorted(pairs)]


def notify_intervention(db: Session, obj: Intervention, title: str):
    if obj.technician_id:
        notify(db, obj.technician_id, title, obj.title, "interventions", obj.id)
    ids = [a.id for a in obj.recipients] or (
        [obj.apartment_id] if obj.apartment_id else []
    )
    # A draft anomaly and another client's private ticket must not leak via notifications.
    if obj.anomaly and not obj.anomaly.inspection.published:
        return
    for purchase in owners(db, ids):
        if not obj.ticket or obj.ticket.client_id == purchase.client_id:
            notify(
                db,
                purchase.client_id,
                title,
                obj.title,
                "interventions",
                obj.id,
                purchase.apartment_id,
            )


def get_record(db: Session, model, record_id: int):
    obj = db.get(model, record_id)
    if not obj:
        raise HTTPException(422, "La référence sélectionnée n’existe pas.")
    return obj


def selected_apartments(db: Session, ids: list[int], building_id: int):
    apartments = list(db.scalars(select(Apartment).where(Apartment.id.in_(set(ids)))))
    if len(apartments) != len(set(ids)) or any(
        a.building_id != building_id for a in apartments
    ):
        raise HTTPException(
            422, "Tous les appartements doivent appartenir au bâtiment sélectionné."
        )
    return apartments


def send_link(email: str, link: str, purpose: str):
    from .mail_queue import enqueue_link

    return enqueue_link(email, link, purpose)


TRANSITIONS = {
    "to_schedule": {"planned"},
    "planned": {"in_progress", "on_hold", "to_schedule"},
    "in_progress": {"on_hold", "completed"},
    "on_hold": {"in_progress", "planned"},
    "completed": {"closed", "in_progress"},
    "closed": set(),
    "cancelled": set(),
}


def progress_intervention(
    db: Session, obj: Intervention, status: str, report: str, actor: User
):
    if actor.role not in {"admin", "technician"}:
        raise HTTPException(
            403, "Seuls l’administrateur et le technicien affecté peuvent intervenir."
        )
    if actor.role == "technician" and obj.technician_id != actor.id:
        raise HTTPException(404, "Intervention introuvable.")
    if status == obj.status:
        if obj.status in {"completed", "closed"}:
            raise HTTPException(409, "L’intervention est déjà soumise ou clôturée.")
        obj.completion_report = report
        return
    if status not in TRANSITIONS[obj.status]:
        raise HTTPException(
            409, "Ce changement d’état n’est pas autorisé depuis l’état actuel."
        )
    if status == "closed" or obj.status == "completed":
        if actor.role != "admin":
            raise HTTPException(
                403, "L’administrateur doit valider la clôture ou demander une reprise."
            )
    if status == "planned" and (not obj.technician_id or not obj.scheduled_date):
        raise HTTPException(
            422, "Affectez un technicien et une date avant de planifier."
        )
    if status == "completed" and len(report.strip()) < 10:
        raise HTTPException(
            422, "Un compte rendu d’au moins 10 caractères est obligatoire."
        )
    old = obj.status
    obj.status = status
    if old == "on_hold" and status != "on_hold":
        from .workflows import clear_wait

        clear_wait(obj)
    obj.completion_report = report or obj.completion_report
    if status == "in_progress":
        obj.started_at = obj.started_at or now()
        obj.finished_at = None
    if status == "completed":
        obj.finished_at = now()
        notify_admins(db, "Intervention à valider", obj.title, "interventions", obj.id)
    if status == "closed":
        notify_admins(
            db,
            "Travaux clôturés : résolution à confirmer",
            obj.title,
            "interventions",
            obj.id,
        )
    db.add(
        StatusChange(
            intervention_id=obj.id,
            actor_id=actor.id,
            previous_status=old,
            new_status=status,
        )
    )
    audit(
        db,
        actor,
        "État de l’intervention modifié",
        "interventions",
        obj.id,
        f"{old} → {status}",
    )
    notify_intervention(db, obj, "Avancement de l’intervention")
