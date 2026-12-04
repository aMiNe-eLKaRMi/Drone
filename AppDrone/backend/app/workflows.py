"""Business decisions independent from CRUD: no closure silently proves resolution."""

from datetime import timedelta, date, timezone
from fastapi import HTTPException
from sqlalchemy import select
from .access import accessible, scoped_query, owned_ids
from .models import (
    Apartment,
    CaseEvent,
    Inspection,
    Intervention,
    Notification,
    ReopenRequest,
    ResolutionDecision,
    Ticket,
    Anomaly,
    User,
    Zone,
    now,
)
from .services import audit, notify, notify_admins, notify_intervention, owners


def utc(value):
    return (
        value.astimezone(timezone.utc).replace(tzinfo=None)
        if value and value.tzinfo
        else value
    )


def event(db, kind, obj, actor, action, payload=None, visibility="public"):
    db.add(
        CaseEvent(
            resource_type=kind,
            resource_id=obj.id,
            actor_id=actor.id,
            action=action,
            payload=payload or {},
            visibility=visibility,
        )
    )
    if hasattr(obj, "updated_at"):
        obj.updated_at = now()
    audit(db, actor, action, kind, obj.id)


def validate_zone(db, zone_id, building_id):
    if not zone_id:
        return None
    zone = db.get(Zone, zone_id)
    if not zone or zone.building_id != building_id:
        raise HTTPException(422, "La zone doit appartenir au bâtiment choisi.")
    return zone


def clear_wait(obj):
    for field in ("hold_reason", "hold_explanation", "next_action"):
        setattr(obj, field, "")
    obj.next_actor_id = None
    obj.follow_up_at = None


def notify_problem(db, kind, obj, title):
    if kind == "tickets":
        building_id = obj.zone.building_id if obj.zone else None
        notify(
            db,
            obj.client_id,
            title,
            obj.title,
            kind,
            obj.id,
            obj.apartment_id,
            building_id,
        )
    else:
        if not obj.inspection.published:
            return
        for owner in owners(db, [a.id for a in obj.recipients]):
            notify(
                db, owner.client_id, title, obj.title, kind, obj.id, owner.apartment_id
            )


def hold_case(db, kind, obj, payload, actor):
    if kind != "interventions" and actor.role != "admin":
        raise HTTPException(403, "L’administrateur organise l’attente de ce dossier.")
    if getattr(obj, "status", None) in {
        "closed",
        "completed",
        "cancelled",
        "resolved",
        "rejected",
    }:
        raise HTTPException(409, "Ce dossier est fermé ou soumis pour validation.")
    values = payload.model_dump()
    if not all(
        values.get(k)
        for k in (
            "hold_reason",
            "hold_explanation",
            "next_actor_id",
            "next_action",
            "follow_up_at",
        )
    ):
        raise HTTPException(
            422,
            "Précisez le motif, l’explication client, le responsable, la prochaine action et la date de suivi.",
        )
    follow = utc(payload.follow_up_at)
    if follow <= now():
        raise HTTPException(422, "La date de suivi doit être future.")
    person = db.get(User, payload.next_actor_id)
    if not person or not person.active:
        raise HTTPException(422, "Responsable de la prochaine action invalide.")
    if person.role == "client":
        try:
            accessible(db, kind, obj.id, person)
        except HTTPException:
            raise HTTPException(422, "Le client désigné doit avoir accès à ce dossier.")
    elif person.role == "technician":
        if kind == "interventions" and obj.technician_id != person.id:
            raise HTTPException(422, "Choisissez le technicien affecté.")
        if kind != "interventions":
            try:
                accessible(db, kind, obj.id, person)
            except HTTPException:
                raise HTTPException(
                    422, "Affectez d’abord ce dossier au technicien désigné."
                )
    for field in ("hold_reason", "hold_explanation", "next_actor_id", "next_action"):
        setattr(obj, field, getattr(payload, field))
    obj.follow_up_at = follow
    event(
        db,
        kind,
        obj,
        actor,
        "Mise en attente expliquée",
        dict(
            reason=payload.hold_explanation,
            next_action=payload.next_action,
            follow_up_at=follow.isoformat(),
        ),
    )


def inspect_work(db, obj, payload, actor):
    from .access import inspection_writable

    inspection_writable(obj, actor)
    if payload.status not in {"in_progress", "completed"}:
        raise HTTPException(422, "Renseignez une inspection en cours ou terminée.")
    if payload.status == "completed" and (
        not payload.completed_date or payload.completed_date > date.today()
    ):
        raise HTTPException(422, "Une date de réalisation valide est obligatoire.")
    for key, value in payload.model_dump().items():
        setattr(obj, key, value)
    event(db, "inspections", obj, actor, "Inspection renseignée")


def submit_inspection(db, obj, actor):
    from .access import inspection_writable

    inspection_writable(obj, actor)
    if (
        obj.status != "completed"
        or not obj.completed_date
        or not obj.observations.strip()
        or not obj.conclusion.strip()
    ):
        raise HTTPException(
            422,
            "Terminez l’inspection avec une date, des observations et une conclusion avant soumission.",
        )
    obj.review_status = "submitted"
    obj.submitted_at = now()
    event(db, "inspections", obj, actor, "Inspection soumise à validation")
    notify_admins(db, "Inspection à valider", obj.title, "inspections", obj.id)


def review_inspection(db, obj, payload, actor):
    if obj.published:
        raise HTTPException(409, "Retirez d’abord la publication.")
    if payload.decision == "approve" and obj.review_status != "submitted":
        raise HTTPException(409, "Une soumission est obligatoire avant validation.")
    if payload.decision == "request_changes" and len(payload.reason.strip()) < 10:
        raise HTTPException(
            422, "Précisez les corrections attendues (10 caractères minimum)."
        )
    obj.review_status = (
        "approved" if payload.decision == "approve" else "changes_requested"
    )
    obj.reviewed_at = now()
    obj.reviewed_by_id = actor.id
    obj.review_reason = payload.reason
    event(
        db,
        "inspections",
        obj,
        actor,
        (
            "Inspection validée"
            if payload.decision == "approve"
            else "Corrections demandées"
        ),
        {"reason": payload.reason},
    )
    notify(
        db,
        obj.responsible_id,
        (
            "Validation de votre inspection"
            if payload.decision == "approve"
            else "Inspection à corriger"
        ),
        payload.reason or obj.title,
        "inspections",
        obj.id,
    )


def resolve_problem(db, kind, obj, payload, actor):
    if kind not in {"tickets", "anomalies"}:
        raise HTTPException(404, "Dossier de problème introuvable.")
    choice = payload.decision
    if actor.role == "technician":
        raise HTTPException(
            403, "Le compte rendu du technicien ne vaut pas confirmation de résolution."
        )
    if actor.role == "client" and choice not in {"confirm", "persists"}:
        raise HTTPException(
            403, "Vous pouvez confirmer le résultat ou signaler sa persistance."
        )
    if actor.role == "admin" and len(payload.reason.strip()) < 10:
        raise HTTPException(
            422, "Toute décision administrative exige un motif explicite."
        )
    if choice == "persists" and len(payload.reason.strip()) < 10:
        raise HTTPException(422, "Décrivez pourquoi le problème persiste.")
    field = Intervention.ticket_id if kind == "tickets" else Intervention.anomaly_id
    open_work = db.scalar(
        select(Intervention.id).where(
            field == obj.id, Intervention.status.not_in({"closed", "cancelled"})
        )
    )
    if choice in {"confirm", "resolve", "request_confirmation"} and open_work:
        raise HTTPException(
            409,
            "Clôturez ou annulez les interventions encore ouvertes avant de confirmer la résolution.",
        )
    if choice in {"confirm", "resolve"} and obj.control_inspection_id:
        control = db.get(Inspection, obj.control_inspection_id)
        if control.status != "completed" or control.review_status != "approved":
            raise HTTPException(
                409, "La visite de contrôle doit être terminée et validée."
            )
    if choice == "request_confirmation":
        clear_wait(obj)
        if obj.status == "on_hold":
            obj.status = "in_progress"
        obj.resolution_status = "awaiting_confirmation"
        obj.confirmation_due_at = now() + timedelta(days=7)
        obj.next_actor_id = obj.client_id if kind == "tickets" else actor.id
        obj.next_action = (
            "Confirmer le résultat des travaux ou indiquer que le problème persiste."
        )
        obj.follow_up_at = obj.confirmation_due_at
    elif choice == "control_required":
        control = (
            db.get(Inspection, payload.control_inspection_id)
            if payload.control_inspection_id
            else None
        )
        building_id = (
            obj.apartment.building_id
            if kind == "tickets" and obj.apartment
            else (
                obj.zone.building_id
                if kind == "tickets"
                else obj.inspection.building_id
            )
        )
        if not control or control.building_id != building_id:
            raise HTTPException(
                422, "Sélectionnez une visite de contrôle du même bâtiment."
            )
        obj.control_inspection_id = control.id
        obj.resolution_status = "control_required"
    elif choice == "persists":
        obj.resolution_status = "disputed"
    elif choice == "confirm":
        if obj.resolution_status != "awaiting_confirmation":
            raise HTTPException(409, "Aucune confirmation n’est actuellement demandée.")
        # One owner cannot resolve a common anomaly on behalf of all recipients.
        if kind == "tickets":
            obj.resolution_status = "resolved"
            obj.status = "resolved"
    elif choice == "resolve":
        if (
            obj.resolution_status == "awaiting_confirmation"
            and obj.confirmation_due_at
            and now() < obj.confirmation_due_at
            and not payload.override_client
        ):
            replies = list(
                db.scalars(
                    select(ResolutionDecision).where(
                        getattr(
                            ResolutionDecision,
                            "ticket_id" if kind == "tickets" else "anomaly_id",
                        )
                        == obj.id,
                        ResolutionDecision.decision == "confirm",
                        ResolutionDecision.created_at
                        >= obj.confirmation_due_at - timedelta(days=7),
                    )
                )
            )
            recipients = (
                {obj.client_id}
                if kind == "tickets"
                else {p.client_id for p in owners(db, [a.id for a in obj.recipients])}
            )
            if not recipients.issubset({r.actor_id for r in replies}):
                raise HTTPException(
                    409,
                    "Attendez le retour client ou cochez la validation administrative motivée. Le délai normal est de 7 jours.",
                )
        obj.resolution_status = "resolved"
        obj.status = "resolved"
    if obj.resolution_status == "resolved":
        clear_wait(obj)
    decision = ResolutionDecision(
        actor_id=actor.id,
        decision=choice,
        reason=payload.reason or "Résolution confirmée par le client.",
        **{("ticket_id" if kind == "tickets" else "anomaly_id"): obj.id}
    )
    db.add(decision)
    event(
        db,
        kind,
        obj,
        actor,
        "Décision sur la résolution",
        {
            "decision": choice,
            "reason": decision.reason,
            "override_client": payload.override_client,
            "confirmation_due_at": (
                obj.confirmation_due_at.isoformat() if obj.confirmation_due_at else None
            ),
        },
    )
    notify_problem(db, kind, obj, "Mise à jour de la résolution")
    if actor.role == "client":
        notify_admins(db, "Retour du client sur la résolution", obj.title, kind, obj.id)


def set_appointment(db, obj, payload, actor):
    if obj.status in {"completed", "closed", "cancelled"}:
        raise HTTPException(409, "Cette intervention ne peut plus être planifiée.")
    technician = db.scalar(
        select(User).where(User.id == payload.technician_id).with_for_update()
    )
    if (
        not technician
        or technician.role != "technician"
        or not technician.active
        or not technician.activated
    ):
        raise HTTPException(422, "Choisissez un technicien actif et activé.")
    conflicts = list(
        db.scalars(
            select(Intervention).where(
                Intervention.id != obj.id,
                Intervention.technician_id == technician.id,
                Intervention.status.not_in({"completed", "closed", "cancelled"}),
                Intervention.appointment_status != "cancelled",
                Intervention.scheduled_start < payload.end,
                Intervention.scheduled_end > payload.start,
            )
        )
    )
    if conflicts and not payload.allow_conflict:
        raise HTTPException(
            409,
            "Conflit de créneau avec : "
            + ", ".join(i.reference for i in conflicts)
            + ". Choisissez un autre horaire ou justifiez explicitement le maintien.",
        )
    if (obj.scheduled_start or payload.allow_conflict) and len(
        payload.reason.strip()
    ) < 10:
        raise HTTPException(422, "Un report ou un conflit accepté exige un motif.")
    old = dict(
        start=obj.scheduled_start.isoformat() if obj.scheduled_start else None,
        end=obj.scheduled_end.isoformat() if obj.scheduled_end else None,
    )
    obj.scheduled_start = payload.start
    obj.scheduled_end = payload.end
    obj.scheduled_date = payload.start.date()
    obj.technician_id = technician.id
    obj.appointment_status = "proposed"
    obj.appointment_reason = payload.reason
    obj.client_availability = payload.client_availability
    obj.access_instructions = payload.access_instructions
    if obj.status == "to_schedule":
        obj.status = "planned"
    event(
        db,
        "interventions",
        obj,
        actor,
        "Rendez-vous proposé" if not old["start"] else "Rendez-vous reporté",
        dict(
            previous=old,
            start=payload.start.isoformat(),
            end=payload.end.isoformat(),
            reason=payload.reason,
            conflict_override=payload.allow_conflict,
        ),
    )
    db.flush()
    db.expire(obj, ["technician"])
    notify_intervention(db, obj, "Nouveau créneau proposé, à confirmer")


def appointment_reply(db, obj, payload, actor):
    if obj.appointment_status not in {"proposed", "change_requested", "confirmed"}:
        raise HTTPException(409, "Aucune proposition de rendez-vous à confirmer.")
    if actor.role == "technician":
        raise HTTPException(
            403, "La réception d’une mission ne confirme pas le rendez-vous du client."
        )
    if payload.decision == "request_change" and len(payload.reason.strip()) < 5:
        raise HTTPException(422, "Précisez le changement demandé.")
    if actor.role == "admin" and len(payload.reason.strip()) < 10:
        raise HTTPException(
            422,
            "La confirmation administrative exige un motif, notamment pour l’accès commun.",
        )
    if actor.role == "client" and obj.apartment_id is None and obj.ticket_id is None:
        raise HTTPException(
            403,
            "La société organise l’accès aux parties communes ; votre retour doit passer par un commentaire.",
        )
    obj.appointment_status = (
        "confirmed" if payload.decision == "confirm" else "change_requested"
    )
    obj.appointment_reason = payload.reason
    event(
        db,
        "interventions",
        obj,
        actor,
        (
            "Rendez-vous confirmé"
            if payload.decision == "confirm"
            else "Changement de rendez-vous demandé"
        ),
        {"reason": payload.reason},
    )
    notify_intervention(
        db,
        obj,
        (
            "Confirmation du rendez-vous"
            if payload.decision == "confirm"
            else "Changement de rendez-vous demandé"
        ),
    )
    notify_admins(db, "Réponse au rendez-vous", obj.title, "interventions", obj.id)
