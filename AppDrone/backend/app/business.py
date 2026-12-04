"""Explicit business actions layered over the existing resource API."""

from datetime import timedelta, timezone
from zoneinfo import ZoneInfo
from importlib.resources import files
from functools import lru_cache
import os
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import Session
from . import schemas as S
from .access import accessible, scoped_query, MODELS
from .database import get_db
from .models import (
    Anomaly,
    Apartment,
    Comment,
    Inspection,
    Intervention,
    ReopenRequest,
    Ticket,
    User,
    Zone,
    now,
)
from .security import current_user, administrator
from .presentation import serialize, detail
from .services import audit, notify, notify_admins
from . import workflows as W

router = APIRouter(tags=["Parcours métier"])


@router.post("/zones", status_code=201)
def create_zone(
    payload: S.ZoneInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    accessible(db, "buildings", payload.building_id, actor)
    obj = Zone(**payload.model_dump(), reference="ZONE-" + uuid4().hex[:10].upper())
    db.add(obj)
    db.flush()
    audit(db, actor, "Zone créée", "zones", obj.id, obj.name)
    db.commit()
    return serialize(db, "zones", obj, actor)


@router.patch("/zones/{ident}")
def update_zone(
    ident: int,
    payload: S.ZoneInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "zones", ident, actor)
    if obj.building_id != payload.building_id:
        raise HTTPException(
            409, "Le bâtiment d’une zone existante ne peut pas être remplacé."
        )
    for key, value in payload.model_dump().items():
        setattr(obj, key, value)
    audit(db, actor, "Zone modifiée", "zones", obj.id)
    db.commit()
    return serialize(db, "zones", obj, actor)


@router.post("/inspections/{ident}/work")
def inspection_work(
    ident: int,
    payload: S.InspectionWork,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "inspections", ident, actor)
    W.inspect_work(db, obj, payload, actor)
    db.commit()
    return detail(db, "inspections", obj, actor)


@router.post("/inspections/{ident}/submit")
def inspection_submit(
    ident: int, actor: User = Depends(current_user), db: Session = Depends(get_db)
):
    obj = accessible(db, "inspections", ident, actor)
    W.submit_inspection(db, obj, actor)
    db.commit()
    return detail(db, "inspections", obj, actor)


@router.post("/inspections/{ident}/review")
def inspection_review(
    ident: int,
    payload: S.ReviewInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "inspections", ident, actor)
    W.review_inspection(db, obj, payload, actor)
    db.commit()
    return detail(db, "inspections", obj, actor)


@router.post("/interventions/{ident}/appointment")
def appointment(
    ident: int,
    payload: S.AppointmentInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "interventions", ident, actor)
    db.refresh(obj, with_for_update=True)
    W.set_appointment(db, obj, payload, actor)
    db.commit()
    return detail(db, "interventions", obj, actor)


@router.post("/interventions/{ident}/appointment-reply")
def appointment_response(
    ident: int,
    payload: S.AppointmentReply,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "interventions", ident, actor)
    db.refresh(obj, with_for_update=True)
    W.appointment_reply(db, obj, payload, actor)
    db.commit()
    return detail(db, "interventions", obj, actor)


@router.post("/interventions/{ident}/cancel")
def cancel_intervention(
    ident: int,
    payload: S.ReasonInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "interventions", ident, actor)
    if obj.status in {"closed", "completed", "cancelled"}:
        raise HTTPException(
            409,
            "Les travaux terminés, clôturés ou déjà annulés ne peuvent pas être annulés.",
        )
    from .models import StatusChange

    db.add(
        StatusChange(
            intervention_id=obj.id,
            actor_id=actor.id,
            previous_status=obj.status,
            new_status="cancelled",
        )
    )
    obj.status = "cancelled"
    W.clear_wait(obj)
    obj.appointment_status = "cancelled"
    obj.cancellation_reason = payload.reason
    W.event(
        db,
        "interventions",
        obj,
        actor,
        "Intervention annulée",
        {"reason": payload.reason},
    )
    from .services import notify_intervention

    notify_intervention(db, obj, "Intervention annulée : consultez le motif")
    db.commit()
    return detail(db, "interventions", obj, actor)


@router.post("/{kind}/{ident}/hold")
def put_on_hold(
    kind: str,
    ident: int,
    payload: S.HoldInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "anomalies", "interventions"}:
        raise HTTPException(404, "Dossier introuvable.")
    obj = accessible(db, kind, ident, actor)
    if actor.role == "client":
        raise HTTPException(403, "Seule l’équipe organise la mise en attente.")
    W.hold_case(db, kind, obj, payload, actor)
    if kind == "interventions":
        from .services import progress_intervention

        progress_intervention(db, obj, "on_hold", obj.completion_report, actor)
    else:
        obj.status = "on_hold"
        W.notify_problem(db, kind, obj, "Une prochaine action est prévue")
    db.commit()
    return detail(db, kind, obj, actor)


@router.post("/{kind}/{ident}/resume")
def resume_case(
    kind: str,
    ident: int,
    payload: S.ReasonInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "anomalies", "interventions"}:
        raise HTTPException(404, "Dossier introuvable.")
    if actor.role == "client" or (kind != "interventions" and actor.role != "admin"):
        raise HTTPException(403, "Seule l’équipe responsable reprend le traitement.")
    obj = accessible(db, kind, ident, actor)
    db.refresh(obj, with_for_update=True)
    if obj.status != "on_hold":
        raise HTTPException(409, "Ce dossier n’est pas en attente.")
    if kind == "interventions":
        from .services import progress_intervention

        progress_intervention(db, obj, "in_progress", obj.completion_report, actor)
    else:
        obj.status = "in_progress"
        W.clear_wait(obj)
    W.event(db, kind, obj, actor, "Traitement repris", {"reason": payload.reason})
    db.commit()
    return detail(db, kind, obj, actor)


@router.post("/{kind}/{ident}/triage")
def assign_case(
    kind: str,
    ident: int,
    payload: S.TriageInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "anomalies"}:
        raise HTTPException(404, "Dossier introuvable.")
    person = db.get(User, payload.assignee_id)
    if not person or not person.active or person.role not in {"admin", "technician"}:
        raise HTTPException(422, "Choisissez un collaborateur actif.")
    obj = accessible(db, kind, ident, actor)
    obj.assignee_id = person.id
    W.event(
        db,
        kind,
        obj,
        actor,
        "Responsable de dossier désigné",
        {"assignee_name": person.name},
    )
    db.commit()
    return detail(db, kind, obj, actor)


@router.post("/{kind}/{ident}/resolution")
def resolution(
    kind: str,
    ident: int,
    payload: S.ResolutionInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "anomalies"}:
        raise HTTPException(404, "Problème introuvable.")
    obj = accessible(db, kind, ident, actor)
    db.refresh(obj, with_for_update=True)
    if payload.decision == "persists" and obj.status == "resolved":
        raise HTTPException(
            409,
            "Créez une demande de reprise afin de préserver la décision précédente.",
        )
    W.resolve_problem(db, kind, obj, payload, actor)
    db.commit()
    return detail(db, kind, obj, actor)


@router.post("/{kind}/{ident}/control-visit", status_code=201)
def control_visit(
    kind: str,
    ident: int,
    payload: S.ControlVisitInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "anomalies"}:
        raise HTTPException(404, "Dossier introuvable.")
    obj = accessible(db, kind, ident, actor)
    responsible = db.get(User, payload.responsible_id)
    if (
        not responsible
        or not responsible.active
        or responsible.role not in {"admin", "technician"}
    ):
        raise HTTPException(422, "Responsable de visite invalide.")
    if kind == "tickets":
        building_id = (
            obj.apartment.building_id if obj.apartment else obj.zone.building_id
        )
        apt_ids = (
            [obj.apartment_id]
            if obj.apartment_id
            else list(
                db.scalars(
                    scoped_query("apartments", db.get(User, obj.client_id))
                    .where(Apartment.building_id == building_id)
                    .with_only_columns(Apartment.id)
                )
            )
        )
    else:
        building_id = obj.inspection.building_id
        apt_ids = [a.id for a in obj.recipients]
    inspection = Inspection(
        reference="CTRL-" + uuid4().hex[:10].upper(),
        title="Contrôle : " + obj.title[:185],
        building_id=building_id,
        zone_id=obj.zone_id,
        target_type=(
            "common"
            if obj.zone_id
            else "apartment" if len(apt_ids) == 1 else "building"
        ),
        location=obj.zone.name if obj.zone else "Visite de contrôle",
        responsible_id=responsible.id,
        scheduled_date=payload.scheduled_date,
        apartments=list(db.scalars(select(Apartment).where(Apartment.id.in_(apt_ids)))),
    )
    db.add(inspection)
    db.flush()
    obj.control_inspection_id = inspection.id
    obj.resolution_status = "control_required"
    W.event(
        db,
        kind,
        obj,
        actor,
        "Visite de contrôle planifiée",
        {"inspection_id": inspection.id, "reason": payload.reason},
    )
    notify(
        db,
        responsible.id,
        "Visite de contrôle affectée",
        inspection.title,
        "inspections",
        inspection.id,
    )
    db.commit()
    return detail(db, "inspections", inspection, actor)


def reopen_parent(obj):
    for kind, field in (
        ("tickets", "ticket_id"),
        ("anomalies", "anomaly_id"),
        ("interventions", "intervention_id"),
    ):
        if getattr(obj, field):
            return kind, getattr(obj, field)


@router.post("/{kind}/{ident}/reopen", status_code=201)
def request_reopen(
    kind: str,
    ident: int,
    payload: S.ReopenInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "anomalies", "interventions"}:
        raise HTTPException(404, "Dossier introuvable.")
    if actor.role != "client":
        raise HTTPException(
            403, "Une demande de reprise est déposée par le client concerné."
        )
    obj = accessible(db, kind, ident, actor)
    db.refresh(obj, with_for_update=True)
    closed = obj.status in (
        {"closed"} if kind == "interventions" else {"resolved", "rejected"}
    )
    if not closed:
        raise HTTPException(
            409, "La demande de reprise concerne un dossier clôturé, résolu ou rejeté."
        )
    field = (
        "intervention_id"
        if kind == "interventions"
        else "ticket_id" if kind == "tickets" else "anomaly_id"
    )
    # The same client cannot bypass the duplicate check by switching between a
    # resolved problem and one of its closed interventions.
    root_kind, root_id = kind, obj.id
    if kind == "interventions":
        if obj.ticket_id:
            root_kind, root_id = "tickets", obj.ticket_id
        elif obj.anomaly_id:
            root_kind, root_id = "anomalies", obj.anomaly_id
    # Lock the root case row so concurrent reopen requests are serialised.
    db.scalar(
        select(MODELS[root_kind])
        .where(MODELS[root_kind].id == root_id)
        .with_for_update()
    )
    if root_kind == "tickets":
        same = or_(
            ReopenRequest.ticket_id == root_id,
            ReopenRequest.intervention_id.in_(
                select(Intervention.id).where(Intervention.ticket_id == root_id)
            ),
        )
    elif root_kind == "anomalies":
        same = or_(
            ReopenRequest.anomaly_id == root_id,
            ReopenRequest.intervention_id.in_(
                select(Intervention.id).where(Intervention.anomaly_id == root_id)
            ),
        )
    else:
        same = ReopenRequest.intervention_id == root_id
    existing = db.scalar(
        select(ReopenRequest).where(
            same,
            ReopenRequest.client_id == actor.id,
            ReopenRequest.status.in_({"pending", "accepted"}),
        )
    )
    if existing:
        raise HTTPException(
            409, f"Une reprise est déjà ouverte : {existing.reference}."
        )
    request = ReopenRequest(
        reference="REP-" + uuid4().hex[:10].upper(),
        client_id=actor.id,
        reason=payload.reason,
        **{field: obj.id},
    )
    db.add(request)
    db.flush()
    W.event(
        db,
        kind,
        obj,
        actor,
        "Demande de reprise déposée",
        {"reopen_id": request.id, "reason": payload.reason},
    )
    notify_admins(db, "Reprise à examiner", request.reference, "reopens", request.id)
    db.commit()
    return detail(db, "reopens", request, actor)


@router.post("/reopens/{ident}/decision")
def decide_reopen(
    ident: int,
    payload: S.ReopenDecision,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "reopens", ident, actor)
    db.refresh(obj, with_for_update=True)
    if obj.status not in {"pending", "accepted"}:
        raise HTTPException(409, "Cette reprise a déjà reçu une décision finale.")
    if payload.status == "completed" and db.scalar(
        select(Intervention.id).where(
            Intervention.reopen_request_id == obj.id,
            Intervention.status.not_in({"closed", "cancelled"}),
        )
    ):
        raise HTTPException(409, "Des travaux de reprise sont encore ouverts.")
    obj.status = payload.status
    obj.decision_reason = payload.reason
    obj.decided_by_id = actor.id
    obj.decided_at = now()
    W.event(
        db,
        "reopens",
        obj,
        actor,
        "Décision sur la reprise",
        {"status": payload.status, "reason": payload.reason},
    )
    try:
        accessible(db, "reopens", obj.id, db.get(User, obj.client_id))
    except HTTPException:
        pass  # A former owner no longer receives new private dossier information.
    else:
        notify(
            db,
            obj.client_id,
            "Décision sur votre demande de reprise",
            obj.reference,
            "reopens",
            obj.id,
        )
    db.commit()
    return detail(db, "reopens", obj, actor)


@router.post("/email-deliveries/{ident}/retry")
def retry_email(
    ident: int, actor: User = Depends(administrator), db: Session = Depends(get_db)
):
    from .mail_queue import attempt_delivery

    job = accessible(db, "email-deliveries", ident, actor)
    db.refresh(job, with_for_update=True)
    attempt_delivery(db, job)
    audit(db, actor, "Reprise d’un envoi email", "email-deliveries", job.id)
    db.commit()
    return serialize(db, "email-deliveries", job, actor)


def action_filter(kind, query, action):
    active = {"to_schedule", "planned", "in_progress", "on_hold"}
    if not action:
        return query
    if kind == "tickets":
        if action == "resolution_review":
            work = Intervention.ticket_id == Ticket.id
            return query.where(
                or_(
                    Ticket.resolution_status == "legacy_unverified",
                    and_(
                        Ticket.resolution_status == "open",
                        select(Intervention.id)
                        .where(work, Intervention.status == "closed")
                        .exists(),
                        ~select(Intervention.id)
                        .where(
                            work, Intervention.status.not_in({"closed", "cancelled"})
                        )
                        .exists(),
                    ),
                )
            )
        if action == "unanswered":
            return query.where(
                Ticket.status.not_in({"resolved", "rejected"}),
                ~select(Comment.id)
                .where(
                    Comment.ticket_id == Ticket.id,
                    Comment.visibility == "public",
                    Comment.author.has(User.role == "admin"),
                )
                .exists(),
            )
        if action == "unassigned":
            return query.where(
                Ticket.assignee_id.is_(None),
                Ticket.status.not_in({"resolved", "rejected"}),
            )
        if action == "confirmation":
            return query.where(Ticket.resolution_status == "awaiting_confirmation")
    if kind == "inspections":
        if action == "validation":
            return query.where(Inspection.review_status == "submitted")
        if action == "to_complete":
            return query.where(
                Inspection.review_status.in_({"draft", "changes_requested"}),
                Inspection.status != "cancelled",
            )
    if kind == "anomalies" and action == "resolution_review":
        work = Intervention.anomaly_id == Anomaly.id
        return query.where(
            or_(
                Anomaly.resolution_status == "legacy_unverified",
                and_(
                    Anomaly.resolution_status == "open",
                    select(Intervention.id)
                    .where(work, Intervention.status == "closed")
                    .exists(),
                    ~select(Intervention.id)
                    .where(work, Intervention.status.not_in({"closed", "cancelled"}))
                    .exists(),
                ),
            )
        )
    if kind == "interventions":
        filters = {
            "unassigned": and_(
                Intervention.technician_id.is_(None), Intervention.status.in_(active)
            ),
            "to_schedule": and_(
                Intervention.status.in_(active),
                or_(
                    Intervention.status == "to_schedule",
                    Intervention.scheduled_start.is_(None),
                ),
            ),
            "appointment": and_(
                Intervention.appointment_status.in_({"proposed", "change_requested"}),
                Intervention.status.in_(active),
            ),
            "overdue": and_(
                Intervention.status.in_(active), Intervention.due_at < now()
            ),
            "validation": Intervention.status == "completed",
            "today": and_(
                Intervention.scheduled_start >= today_bounds()[0],
                Intervention.scheduled_start < today_bounds()[1],
                Intervention.status.in_(active),
            ),
            "reports": Intervention.status == "in_progress",
        }
        if action in filters:
            return query.where(filters[action])
    if kind == "reopens" and action == "open":
        return query.where(ReopenRequest.status.in_({"pending", "accepted"}))
    raise HTTPException(422, "Filtre métier inconnu pour cette rubrique.")


@lru_cache(maxsize=8)
def configured_timezone(name):
    # Use the pinned IANA database rather than an outdated operating-system copy.
    if any(part in {"", ".", ".."} for part in name.split("/")):
        raise ValueError("Fuseau horaire invalide.")
    with files("tzdata.zoneinfo").joinpath(*name.split("/")).open("rb") as stream:
        return ZoneInfo.from_file(stream, key=name)


def today_bounds():
    local = (
        now()
        .replace(tzinfo=timezone.utc)
        .astimezone(configured_timezone(os.environ.get("TZ", "Africa/Casablanca")))
    )
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(timezone.utc).replace(tzinfo=None), (
        start + timedelta(days=1)
    ).astimezone(timezone.utc).replace(tzinfo=None)


@router.get("/action-center")
def action_center(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    def items(kind, action=None, limit=8):
        q = action_filter(kind, scoped_query(kind, actor), action)
        model = MODELS[kind]
        return [
            serialize(db, kind, x, actor)
            for x in db.scalars(q.order_by(model.created_at.desc()).limit(limit))
        ]

    if actor.role == "admin":
        definitions = [
            ("tickets", "unanswered", "Demandes sans réponse"),
            ("tickets", "unassigned", "Signalements sans responsable"),
            ("interventions", "unassigned", "Travaux sans technicien"),
            ("interventions", "to_schedule", "Interventions à planifier"),
            ("interventions", "appointment", "Rendez-vous à confirmer"),
            ("interventions", "overdue", "Échéances dépassées"),
            ("inspections", "validation", "Inspections à valider"),
            ("interventions", "validation", "Comptes rendus à valider"),
            ("reopens", "open", "Reprises à examiner"),
            ("tickets", "resolution_review", "Signalements : résolution à vérifier"),
            ("anomalies", "resolution_review", "Anomalies : résolution à vérifier"),
        ]
        cards = []
        for kind, action, title in definitions:
            q = action_filter(kind, scoped_query(kind, actor), action)
            count = db.scalar(select(func.count()).select_from(q.subquery()))
            cards.append(
                dict(title=title, count=count, href=f"/app/{kind}?action={action}")
            )
        return {
            "cards": cards,
            "tickets": items("tickets", "unanswered"),
            "appointments": items("interventions", "appointment"),
        }
    if actor.role == "technician":
        return {
            "today": items("interventions", "today"),
            "inspections": items("inspections", "to_complete"),
            "reports": items("interventions", "reports"),
        }
    work = (
        scoped_query("interventions", actor)
        .where(
            Intervention.status.not_in({"closed", "cancelled"}),
            Intervention.scheduled_start.is_not(None),
            Intervention.scheduled_end >= now(),
        )
        .order_by(Intervention.scheduled_start)
    )
    tickets = (
        scoped_query("tickets", actor)
        .where(
            or_(
                Ticket.status.not_in({"resolved", "rejected"}),
                Ticket.resolution_status == "legacy_unverified",
            )
        )
        .order_by(Ticket.updated_at.desc())
    )
    return {
        "tickets": [
            serialize(db, "tickets", x, actor) for x in db.scalars(tickets.limit(8))
        ],
        "appointments": [
            serialize(db, "interventions", x, actor) for x in db.scalars(work.limit(5))
        ],
        "confirmations": items("tickets", "confirmation"),
        "anomaly_confirmations": [
            serialize(db, "anomalies", x, actor)
            for x in db.scalars(
                scoped_query("anomalies", actor)
                .where(Anomaly.resolution_status == "awaiting_confirmation")
                .limit(8)
            )
        ],
        "reopens": items("reopens", "open"),
    }
