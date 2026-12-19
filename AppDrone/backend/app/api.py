from datetime import date
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload
from . import schemas as S
from .access import (
    MODELS,
    accessible,
    scoped_query,
    inspection_writable,
)
from .config import settings
from .database import get_db
from .models import (
    Zone,
    Apartment,
    Anomaly,
    AuditLog,
    Building,
    Comment,
    Inspection,
    Intervention,
    Notification,
    Purchase,
    Report,
    ReportApartmentRecipient,
    Residence,
    StatusChange,
    Ticket,
    User,
    SimulatorMission,
    now,
)
from .presentation import detail, serialize, user_data
from .reports import build_pdf
from . import workflows as W
from .report_versions import publish_version
from .security import administrator, current_user, new_action_token, revoke_sessions
from .services import (
    audit,
    get_record,
    notify,
    notify_admins,
    notify_intervention,
    progress_intervention,
    selected_apartments,
    send_link,
)

router = APIRouter(tags=["Gestion immobilière"])


def reference(prefix):
    return f"{prefix}-{date.today():%Y}-{uuid4().hex[:6].upper()}"


def count(db, query):
    return db.scalar(select(func.count()).select_from(query.subquery()))


def counts(db, queries):
    """Several counters read in one round trip instead of one query each."""
    columns = [select(func.count()).select_from(q.subquery()).scalar_subquery()
               for q in queries.values()]
    return dict(zip(queries, db.execute(select(*columns)).one(), strict=True))


def _list_order(kind, model):
    """Places read in their natural order (Bâtiment A, B…; A1, A2…), the rest newest first."""
    if kind == "buildings":
        return (Building.residence_id, Building.code.asc().nulls_last(), Building.name)
    if kind == "apartments":
        # Code order (A2 before A10); codes are stable, never renumbered.
        return (Apartment.building_id, func.length(Apartment.code), Apartment.code, Apartment.reference)
    if kind == "residences":
        return (Residence.name,)
    return (model.created_at.desc(), model.id.desc())


QUIET_AUDIT_ACTIONS = ("Connexion", "Déconnexion", "Run Saada importé")


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    iq = scoped_query("interventions", user)
    active = {"to_schedule", "planned", "in_progress", "on_hold"}
    metric_queries = {
        "apartments": scoped_query("apartments", user),
        "interventions": iq.where(Intervention.status.in_(active)),
        "overdue": iq.where(Intervention.status.in_(active), Intervention.due_at < now()),
        "completed": iq.where(Intervention.status.in_({"completed", "closed"})),
    }
    if user.role != "technician":
        metric_queries.update(
            inspections=scoped_query("inspections", user).where(
                Inspection.status.in_({"planned", "in_progress"})
            ),
            anomalies=scoped_query("anomalies", user).where(Anomaly.status != "resolved"),
            tickets=scoped_query("tickets", user).where(
                Ticket.status.in_({"new", "reviewed", "in_progress", "on_hold"})
            ),
        )
    if user.role == "admin":
        metric_queries.update(
            clients=select(User).where(User.role == "client"),
            residences=select(Residence),
            technicians=select(User).where(User.role == "technician"),
            awaiting_validation=iq.where(Intervention.status == "completed"),
        )
    # Role-scoped overview: every count goes through scoped_query, so a client
    # only counts their own apartments, buildings and inspections.
    iq_all = scoped_query("inspections", user)
    portfolio_queries = {
        "residences": scoped_query("residences", user),
        "buildings": scoped_query("buildings", user),
        "apartments": scoped_query("apartments", user),
        "inspections_active": iq_all.where(Inspection.status.in_({"planned", "in_progress"})),
        "inspections_completed": iq_all.where(Inspection.status == "completed"),
        "inspections_failed": iq_all.where(Inspection.status == "cancelled"),
        "anomalies": scoped_query("anomalies", user),
    }
    values = counts(db, {("metrics", k): q for k, q in metric_queries.items()}
                    | {("portfolio", k): q for k, q in portfolio_queries.items()})
    metrics = {k: values["metrics", k] for k in metric_queries}
    portfolio = {k: values["portfolio", k] for k in portfolio_queries}
    if user.role == "admin":
        mission_status = dict(db.execute(select(SimulatorMission.status, func.count()).group_by(SimulatorMission.status)).all())
        bucket = lambda names: sum(mission_status.get(n, 0) for n in names)
        portfolio.update(
            missions_active=bucket({"planning", "queued", "running", "stop_requested"}),
            missions_ready=bucket({"planned"}),
            missions_finished=bucket({"finished", "completed", "stopped"}),
            missions_failed=bucket({"failed", "plan_failed", "interrupted_sitl", "recovery_required"}),
        )
    severity = []
    upcoming = []
    if user.role != "technician":
        aq = (
            scoped_query("anomalies", user)
            .where(Anomaly.status != "resolved")
            .subquery()
        )
        severity = [
            dict(severity=s, count=c)
            for s, c in db.execute(
                select(aq.c.severity, func.count()).group_by(aq.c.severity)
            )
        ]
        upcoming = [
            serialize(db, "inspections", x, user)
            for x in db.scalars(
                scoped_query("inspections", user)
                .where(Inspection.status.in_({"planned", "in_progress"}))
                .options(*CATALOG_EAGER["inspections"]())
                .order_by(Inspection.scheduled_date)
                .limit(5)
            )
        ]
    sub = iq.subquery()
    breakdown = [
        dict(status=s, count=c)
        for s, c in db.execute(
            select(sub.c.status, func.count()).group_by(sub.c.status)
        )
    ]
    interventions = [
        serialize(db, "interventions", x, user)
        for x in db.scalars(
            iq.where(Intervention.status != "closed")
            .options(*CATALOG_EAGER["interventions"]())
            .order_by(
                Intervention.scheduled_date.asc().nulls_last(),
                Intervention.created_at.desc(),
            )
            .limit(6)
        )
    ]
    activity_kind = "audit" if user.role == "admin" else "notifications"
    activity_model = MODELS[activity_kind]
    activity = [
        serialize(db, activity_kind, x, user)
        for x in db.scalars(
            # Logins and repeated run imports drown the feed: show business actions.
            (scoped_query(activity_kind, user).where(AuditLog.action.not_in(QUIET_AUDIT_ACTIONS))
             if activity_kind == "audit" else scoped_query(activity_kind, user))
            .order_by(activity_model.created_at.desc())
            .limit(6)
        )
    ]
    return dict(
        metrics=metrics,
        severity=severity,
        breakdown=breakdown,
        inspections=upcoming,
        interventions=interventions,
        activity=activity,
        portfolio=portfolio,
        today=date.today(),
        company="Résidia Immobilier",
        demo=settings.demo_seed,
        environment=settings.environment,
    )


CATALOG_EAGER = {
    "apartments": lambda: (joinedload(Apartment.building).joinedload(Building.residence),),
    "zones": lambda: (joinedload(Zone.building).joinedload(Building.residence),),
    "buildings": lambda: (joinedload(Building.residence),),
    "inspections": lambda: (joinedload(Inspection.building).joinedload(Building.residence),
                            joinedload(Inspection.responsible), joinedload(Inspection.zone),
                            selectinload(Inspection.apartments)),
    "anomalies": lambda: (joinedload(Anomaly.inspection).joinedload(Inspection.building).joinedload(Building.residence),
                          joinedload(Anomaly.zone), selectinload(Anomaly.apartments),
                          selectinload(Anomaly.recipients)),
    "interventions": lambda: (joinedload(Intervention.building).joinedload(Building.residence),
                              joinedload(Intervention.technician), joinedload(Intervention.apartment),
                              selectinload(Intervention.recipients)),
}


@router.get("/catalog")
def catalog(user: User = Depends(current_user), db: Session = Depends(get_db)):
    result = {}
    kinds = ["residences", "buildings", "apartments", "zones"]
    if user.role == "admin":
        kinds += ["users", "inspections", "anomalies", "tickets", "reopens"]
    elif user.role == "technician":
        kinds += ["inspections", "anomalies"]
    for kind in kinds:
        query = scoped_query(kind, user).limit(1000)
        if kind in CATALOG_EAGER:  # A-15: load the relations serialize() reads in a few queries, not one per row
            query = query.options(*CATALOG_EAGER[kind]())
        result[kind] = [serialize(db, kind, x, user) for x in db.scalars(query).unique()]
    if user.role != "client":
        result["staff"] = [
            user_data(x)
            for x in db.scalars(
                select(User).where(
                    User.active.is_(True), User.role.in_({"admin", "technician"})
                )
            )
        ]
    return result


@router.post("/users", status_code=201)
def create_user(
    payload: S.UserInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    if db.scalar(select(User).where(User.email == str(payload.email))):
        raise HTTPException(
            409,
            "Un compte utilise déjà cet email. Sélectionnez le client existant lors de l’achat.",
        )
    user = User(**payload.model_dump())
    db.add(user)
    db.flush()
    link = new_action_token(db, user, "activation")
    audit(db, actor, "Compte créé et invitation préparée", "users", user.id, user.name)
    db.commit()
    delivered = send_link(user.email, link, "activation")
    return dict(
        **user_data(user),
        activation_link=link if settings.environment == "development" else None,
        email_delivered=delivered,
    )


@router.patch("/users/{record_id}")
def update_user(
    record_id: int,
    payload: S.UserUpdate,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    user = get_record(db, User, record_id)
    if user.role == "admin":
        raise HTTPException(
            403, "Utilisez votre profil pour modifier votre compte administrateur."
        )
    for key, value in payload.model_dump().items():
        setattr(user, key, value)
    if not user.active:
        revoke_sessions(db, user.id)
    audit(db, actor, "Compte mis à jour", "users", user.id, user.name)
    db.commit()
    return user_data(user)


@router.post("/users/{record_id}/invite")
def invite_user(
    record_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)
):
    user = get_record(db, User, record_id)
    if not user.active:
        raise HTTPException(409, "Réactivez le compte avant d’envoyer une invitation.")
    purpose = "reset" if user.activated else "activation"
    link = new_action_token(db, user, purpose)
    audit(db, actor, "Invitation renouvelée", "users", user.id)
    db.commit()
    delivered = send_link(user.email, link, purpose)
    return {
        "message": "Le lien a été préparé.",
        "link": link if settings.environment == "development" else None,
        "email_delivered": delivered,
    }


def save_property(db, actor, kind, payload, record_id=None):
    model = MODELS[kind]
    obj = get_record(db, model, record_id) if record_id else model()
    values = payload.model_dump()
    if "residence_id" in values:
        get_record(db, Residence, values["residence_id"])
        if record_id and obj.residence_id != values["residence_id"]:
            raise HTTPException(
                409, "La résidence d’un bâtiment existant ne peut pas être changée."
            )
    if "building_id" in values:
        get_record(db, Building, values["building_id"])
        if record_id and obj.building_id != values["building_id"]:
            raise HTTPException(
                409, "Le bâtiment d’un appartement existant ne peut pas être changé."
            )
    if kind == "buildings":
        values["reference"] = (
            obj.reference or values.get("reference") or reference("BAT")
        )
    for key, value in values.items():
        setattr(obj, key, value)
    db.add(obj)
    db.flush()
    audit(
        db,
        actor,
        "Bien mis à jour" if record_id else "Bien créé",
        kind,
        obj.id,
        values.get("name", values.get("reference", "")),
    )
    db.commit()
    return serialize(db, kind, obj, actor)


@router.post("/residences", status_code=201)
def residence_create(
    payload: S.ResidenceInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_property(db, actor, "residences", payload)


@router.patch("/residences/{record_id}")
def residence_update(
    record_id: int,
    payload: S.ResidenceInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_property(db, actor, "residences", payload, record_id)


@router.post("/buildings", status_code=201)
def building_create(
    payload: S.BuildingInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_property(db, actor, "buildings", payload)


@router.patch("/buildings/{record_id}")
def building_update(
    record_id: int,
    payload: S.BuildingInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_property(db, actor, "buildings", payload, record_id)


@router.post("/apartments", status_code=201)
def apartment_create(
    payload: S.ApartmentInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_property(db, actor, "apartments", payload)


@router.patch("/apartments/{record_id}")
def apartment_update(
    record_id: int,
    payload: S.ApartmentInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_property(db, actor, "apartments", payload, record_id)


@router.post("/purchases", status_code=201)
def purchase_create(
    payload: S.PurchaseInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    apartment = db.scalar(
        select(Apartment).where(Apartment.id == payload.apartment_id).with_for_update()
    )
    if not apartment:
        raise HTTPException(422, "Appartement inconnu.")
    link = None
    if payload.client_id:
        client = get_record(db, User, payload.client_id)
    elif payload.client_email:
        email = str(payload.client_email).lower()
        client = db.scalar(select(User).where(User.email == email))
        if not client:
            if not payload.client_name:
                raise HTTPException(422, "Indiquez le nom du nouveau client.")
            client = User(name=payload.client_name, email=email, role="client")
            db.add(client)
            db.flush()
            link = new_action_token(db, client, "activation")
            audit(db, actor, "Compte client créé", "users", client.id, client.name)
    else:
        raise HTTPException(422, "Sélectionnez un client ou indiquez son email.")
    if client.role != "client" or not client.active:
        raise HTTPException(422, "Sélectionnez un compte client actif.")
    previous = db.scalar(
        select(Purchase).where(
            Purchase.apartment_id == apartment.id, Purchase.ended_at.is_(None)
        )
    )
    if previous:
        if not payload.transfer or previous.client_id == client.id:
            raise HTTPException(
                409,
                "Ce bien a déjà un propriétaire. Confirmez le transfert vers un autre client.",
            )
        if payload.purchase_date < previous.purchase_date:
            raise HTTPException(
                422, "Le transfert ne peut pas précéder l’achat précédent."
            )
        previous.ended_at = now()
        # Flush the old ownership before inserting the new one (partial unique index).
        db.flush()
    purchase = Purchase(
        client_id=client.id,
        apartment_id=apartment.id,
        reference=payload.reference,
        purchase_date=payload.purchase_date,
    )
    db.add(purchase)
    db.flush()
    audit(
        db,
        actor,
        "Propriété transférée" if previous else "Achat enregistré",
        "purchases",
        purchase.id,
        f"{apartment.reference} · {client.name}",
    )
    notify(
        db,
        client.id,
        "Un bien vous a été associé",
        apartment.reference,
        "apartments",
        apartment.id,
        apartment.id,
    )
    db.commit()
    delivered = send_link(client.email, link, "activation") if link else False
    return dict(
        **serialize(db, "purchases", purchase, actor),
        activation_link=link if settings.environment == "development" else None,
        email_delivered=delivered,
    )


def save_inspection(db, actor, payload, record_id=None):
    values = payload.model_dump(exclude={"apartment_ids"})
    building = get_record(db, Building, payload.building_id)
    W.validate_zone(db, payload.zone_id, building.id)
    if payload.target_type in {"facade", "common"} and not payload.zone_id:
        raise HTTPException(
            422,
            "Choisissez une zone physique réutilisable pour la façade ou les parties communes.",
        )
    responsible = get_record(db, User, payload.responsible_id)
    if responsible.role not in {"admin", "technician"} or not responsible.active:
        raise HTTPException(
            422, "Le responsable doit être un administrateur ou technicien actif."
        )
    apartments = selected_apartments(db, payload.apartment_ids, building.id)
    if payload.target_type == "apartment" and len(apartments) != 1:
        raise HTTPException(
            422, "Une inspection d’appartement doit cibler exactement un appartement."
        )
    if payload.status == "completed" and (
        not payload.completed_date or payload.completed_date > date.today()
    ):
        raise HTTPException(
            422, "Indiquez une date de réalisation valide pour terminer l’inspection."
        )
    obj = (
        get_record(db, Inspection, record_id)
        if record_id
        else Inspection(reference=reference("INS"))
    )
    if record_id:
        inspection_writable(obj, actor)
    if record_id:
        anomaly_apts = {
            a.id
            for anomaly in db.scalars(
                select(Anomaly).where(Anomaly.inspection_id == obj.id)
            )
            for a in anomaly.recipients
        }
        if not anomaly_apts.issubset({a.id for a in apartments}):
            raise HTTPException(
                409,
                "Les appartements concernés par les anomalies doivent rester destinataires de l’inspection.",
            )
        if obj.building_id != payload.building_id:
            raise HTTPException(
                409, "Le bâtiment d’une inspection existante ne peut pas être changé."
            )
    for key, value in values.items():
        setattr(obj, key, value)
    obj.apartments = apartments
    db.add(obj)
    db.flush()
    audit(
        db,
        actor,
        "Inspection mise à jour" if record_id else "Inspection planifiée",
        "inspections",
        obj.id,
        obj.title,
    )
    db.commit()
    return detail(db, "inspections", obj, actor)


@router.post("/inspections", status_code=201)
def inspection_create(
    payload: S.InspectionInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_inspection(db, actor, payload)


@router.patch("/inspections/{record_id}")
def inspection_update(
    record_id: int,
    payload: S.InspectionInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_inspection(db, actor, payload, record_id)


@router.post("/inspections/{record_id}/publish")
def publish_inspection(
    record_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)
):
    obj = get_record(db, Inspection, record_id)
    db.refresh(obj, with_for_update=True)
    if obj.published:
        raise HTTPException(
            409,
            "Cette version est déjà publiée. Retirez la publication avant une correction.",
        )
    if (
        obj.status != "completed"
        or obj.review_status != "approved"
        or not obj.conclusion.strip()
        or not obj.apartments
    ):
        raise HTTPException(
            422,
            "Terminez, soumettez et faites valider l’inspection avec ses destinataires avant publication.",
        )
    report = publish_version(db, obj, actor)
    obj.published = True
    notify_recipients={(recipient.client_id,recipient.apartment_id) for recipient in report.recipients}
    notify_recipients.update((r.client_id,r.apartment_id) for r in db.scalars(select(ReportApartmentRecipient).where(ReportApartmentRecipient.report_id==report.id)))
    for client_id, apartment_id in notify_recipients:
        notify(
            db,
            client_id,
            "Un rapport est disponible",
            f"{obj.title} — version {report.version}",
            "reports",
            report.id,
            apartment_id,
        )
    audit(
        db,
        actor,
        "Version de rapport publiée",
        "inspections",
        obj.id,
        f"Version {report.version}",
    )
    db.commit()
    return serialize(db, "reports", report, actor)


@router.post("/inspections/{record_id}/unpublish")
def unpublish_inspection(
    record_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)
):
    obj = get_record(db, Inspection, record_id)
    obj.published = False
    audit(db, actor, "Publication retirée", "inspections", obj.id)
    db.commit()
    return {
        "message": "Publication retirée. Demandez les corrections avant toute modification de l’inspection validée."
    }


def save_anomaly(db, actor, payload, record_id=None):
    inspection = accessible(db, "inspections", payload.inspection_id, actor)
    inspection_writable(inspection, actor)
    apartments = selected_apartments(db, payload.apartment_ids, inspection.building_id)
    recipient_ids = (
        payload.recipient_apartment_ids
        if payload.recipient_apartment_ids is not None
        else payload.apartment_ids
    )
    recipients = selected_apartments(db, recipient_ids, inspection.building_id)
    zone_id = payload.zone_id or inspection.zone_id
    W.validate_zone(db, zone_id, inspection.building_id)
    if not apartments and not zone_id:
        raise HTTPException(
            422,
            "Un défaut sans appartement directement affecté doit désigner une zone commune.",
        )
    if not set(recipient_ids).issubset(
        {a.id for a in inspection.apartments}
    ) or not set(payload.apartment_ids).issubset(set(recipient_ids)):
        raise HTTPException(
            422,
            "Les destinataires doivent être ceux de l’inspection et inclure les appartements directement affectés.",
        )
    if not recipient_ids:
        raise HTTPException(
            422, "Sélectionnez explicitement les destinataires de communication."
        )
    obj = accessible(db, "anomalies", record_id, actor) if record_id else Anomaly()
    if record_id and obj.inspection_id != payload.inspection_id:
        raise HTTPException(409, "L’inspection d’origine ne peut pas être remplacée.")
    if payload.status == "resolved" and (not record_id or obj.status != "resolved"):
        raise HTTPException(
            422, "La résolution exige une décision explicite dans le dossier."
        )
    for key, value in payload.model_dump(
        exclude={"apartment_ids", "recipient_apartment_ids"}
    ).items():
        setattr(obj, key, value)
    obj.zone_id = zone_id
    obj.apartments = apartments
    obj.recipients = recipients
    db.add(obj)
    db.flush()
    W.event(
        db,
        "anomalies",
        obj,
        actor,
        "Anomalie proposée" if actor.role == "technician" else "Anomalie renseignée",
    )
    db.commit()
    return detail(db, "anomalies", obj, actor)


@router.post("/anomalies", status_code=201)
def anomaly_create(
    payload: S.AnomalyInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return save_anomaly(db, actor, payload)


@router.patch("/anomalies/{record_id}")
def anomaly_update(
    record_id: int,
    payload: S.AnomalyInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return save_anomaly(db, actor, payload, record_id)


@router.post("/tickets", status_code=201)
def ticket_create(
    payload: S.TicketInput,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if user.role != "client":
        raise HTTPException(403, "Le signalement est créé depuis l’espace client.")
    if payload.submission_key:
        existing = db.scalar(
            select(Ticket).where(Ticket.submission_key == payload.submission_key)
        )
        if existing:
            if existing.client_id != user.id:
                raise HTTPException(409, "Identifiant d’envoi déjà utilisé.")
            accessible(db, "tickets", existing.id, user)
            return detail(db, "tickets", existing, user)
    apartment = (
        accessible(db, "apartments", payload.apartment_id, user)
        if payload.apartment_id
        else None
    )
    zone = accessible(db, "zones", payload.zone_id, user) if payload.zone_id else None
    if not apartment and not zone:
        raise HTTPException(
            422, "Choisissez un appartement ou une zone commune autorisée."
        )
    if apartment and zone and apartment.building_id != zone.building_id:
        raise HTTPException(422, "La zone doit se trouver dans le même bâtiment.")
    obj = Ticket(**payload.model_dump(), client_id=user.id, reference=reference("SIG"))
    db.add(obj)
    db.flush()
    notify_admins(db, "Nouveau signalement client", obj.title, "tickets", obj.id)
    audit(db, user, "Signalement créé", "tickets", obj.id, obj.reference)
    db.commit()
    return detail(db, "tickets", obj, user)


@router.patch("/tickets/{record_id}/status")
def ticket_status(
    record_id: int,
    payload: S.TicketStatus,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    obj = get_record(db, Ticket, record_id)
    if payload.status == "resolved":
        raise HTTPException(
            422, "Utilisez la décision explicite de résolution avec son motif."
        )
    if payload.status == "rejected" and len(payload.reason.strip()) < 10:
        raise HTTPException(422, "Un rejet exige un motif visible par le client.")
    if obj.status == "resolved":
        raise HTTPException(
            409, "Préservez le dossier résolu ; utilisez une demande de reprise."
        )
    if obj.status == "on_hold" and payload.status != "on_hold":
        W.clear_wait(obj)
    obj.status = payload.status
    if payload.status == "rejected":
        obj.rejection_reason = payload.reason
    W.event(
        db,
        "tickets",
        obj,
        actor,
        "Signalement examiné",
        {"status": payload.status, "reason": payload.reason},
    )
    W.notify_problem(db, "tickets", obj, "Votre signalement a été mis à jour")
    db.commit()
    return serialize(db, "tickets", obj, actor)


def save_intervention(db, actor, payload, record_id=None):
    get_record(db, Building, payload.building_id)
    W.validate_zone(db, payload.zone_id, payload.building_id)
    if payload.apartment_id:
        apartment = get_record(db, Apartment, payload.apartment_id)
        if apartment.building_id != payload.building_id:
            raise HTTPException(
                422, "L’appartement doit appartenir au bâtiment choisi."
            )
    if payload.ticket_id and payload.anomaly_id:
        raise HTTPException(
            422, "Choisissez une seule origine : signalement ou anomalie."
        )
    if payload.ticket_id:
        ticket = get_record(db, Ticket, payload.ticket_id)
        if ticket.apartment_id != payload.apartment_id:
            raise HTTPException(
                422, "Le signalement doit concerner le même appartement."
            )
        current_owner = db.scalar(
            select(Purchase).where(
                Purchase.apartment_id == ticket.apartment_id,
                Purchase.ended_at.is_(None),
            )
        )
        if ticket.apartment_id and (
            not current_owner or current_owner.client_id != ticket.client_id
        ):
            raise HTTPException(
                409,
                "Le bien a changé de propriétaire. Créez une intervention indépendante.",
            )
        if ticket.zone_id and payload.zone_id != ticket.zone_id:
            raise HTTPException(422, "Choisissez la zone du signalement.")
        if ticket.status in {"resolved", "rejected"} and not payload.reopen_request_id:
            raise HTTPException(409, "Ce signalement est fermé.")
    if payload.anomaly_id:
        anomaly = get_record(db, Anomaly, payload.anomaly_id)
        if anomaly.inspection.building_id != payload.building_id or (
            payload.apartment_id
            and payload.apartment_id not in [a.id for a in anomaly.apartments]
        ):
            raise HTTPException(422, "La zone choisie doit correspondre à l’anomalie.")
    if not payload.apartment_id and not payload.zone_id:
        raise HTTPException(
            422, "Sélectionnez une zone réutilisable pour les parties communes."
        )
    if payload.technician_id:
        technician = get_record(db, User, payload.technician_id)
        if (
            technician.role != "technician"
            or not technician.active
            or not technician.activated
        ):
            raise HTTPException(
                422, "Choisissez un technicien actif ayant activé son compte."
            )
    obj = (
        get_record(db, Intervention, record_id)
        if record_id
        else Intervention(reference=reference("INT"))
    )
    if record_id and obj.status in {"completed", "closed"}:
        raise HTTPException(
            409,
            "Cette intervention est terminée. Demandez une reprise avant de la modifier.",
        )
    if record_id:
        for field in ("building_id", "apartment_id", "ticket_id", "anomaly_id"):
            if getattr(obj, field) != getattr(payload, field):
                raise HTTPException(
                    409,
                    "La zone et l’origine d’une intervention existante ne peuvent pas être changées.",
                )
    previous_priority = obj.priority if record_id else None
    if (
        record_id
        and previous_priority != payload.priority
        and len(payload.priority_reason.strip()) < 10
    ):
        raise HTTPException(
            422, "Justifiez le changement de priorité (10 caractères minimum)."
        )
    if payload.reopen_request_id:
        request = accessible(db, "reopens", payload.reopen_request_id, actor)
        try:
            accessible(db, "reopens", request.id, db.get(User, request.client_id))
        except HTTPException:
            raise HTTPException(
                409,
                "Le demandeur n’a plus accès au bien. Préservez la reprise historique et créez un dossier indépendant pour le propriétaire courant.",
            )
        if request.status != "accepted":
            raise HTTPException(
                422,
                "La reprise doit être acceptée avant de programmer de nouveaux travaux.",
            )
        from .business import reopen_parent

        pk, pid = reopen_parent(request)
        origin = accessible(db, pk, pid, actor)
        if pk == "interventions":
            if (
                origin.building_id != payload.building_id
                or origin.apartment_id != payload.apartment_id
            ):
                raise HTTPException(
                    422, "Les travaux de reprise doivent concerner le bien initial."
                )
        elif (
            pk == "tickets"
            and payload.ticket_id != pid
            or pk == "anomalies"
            and payload.anomaly_id != pid
        ):
            raise HTTPException(
                422, "L’origine des travaux doit correspondre à la reprise acceptée."
            )
    recipient_ids = payload.recipient_apartment_ids
    if recipient_ids is None:
        recipient_ids = (
            [payload.apartment_id]
            if payload.apartment_id
            else (
                [a.id for a in db.get(Anomaly, payload.anomaly_id).recipients]
                if payload.anomaly_id
                else []
            )
        )
    recipients = selected_apartments(db, recipient_ids, payload.building_id)
    if not payload.apartment_id and not payload.ticket_id and not recipients:
        raise HTTPException(
            422,
            "Sélectionnez explicitement les appartements destinataires de cette intervention commune.",
        )
    if payload.ticket_id and not payload.apartment_id:
        ticket_client = db.get(User, db.get(Ticket, payload.ticket_id).client_id)
        recipients = list(
            db.scalars(
                scoped_query("apartments", ticket_client).where(
                    Apartment.building_id == payload.building_id
                )
            )
        )
    for key, value in payload.model_dump(
        exclude={"recipient_apartment_ids", "priority_reason"}
    ).items():
        setattr(obj, key, value)
    if not record_id:
        obj.status = (
            "planned" if obj.technician_id and obj.scheduled_date else "to_schedule"
        )
    if obj.status in {"planned", "in_progress", "on_hold"} and (
        not obj.technician_id or not obj.scheduled_date
    ):
        raise HTTPException(
            422,
            "Une intervention planifiée ou commencée doit conserver son technicien et sa date.",
        )
    obj.due_at = W.utc(obj.due_at)
    obj.recipients = recipients
    db.add(obj)
    db.flush()
    if record_id and previous_priority != obj.priority:
        W.event(
            db,
            "interventions",
            obj,
            actor,
            "Priorité modifiée",
            {
                "previous": previous_priority,
                "priority": obj.priority,
                "reason": payload.priority_reason,
            },
            "internal",
        )
    if not record_id:
        db.add(
            StatusChange(
                intervention_id=obj.id, actor_id=actor.id, new_status=obj.status
            )
        )
    if obj.ticket_id and not payload.reopen_request_id:
        db.get(Ticket, obj.ticket_id).status = "in_progress"
    if obj.anomaly_id and not payload.reopen_request_id:
        db.get(Anomaly, obj.anomaly_id).status = "in_progress"
    audit(
        db,
        actor,
        "Intervention mise à jour" if record_id else "Intervention créée",
        "interventions",
        obj.id,
        obj.title,
    )
    db.expire(obj, ["technician", "apartment", "building", "ticket", "anomaly"])
    notify_intervention(
        db, obj, "Intervention affectée" if obj.technician_id else "Intervention créée"
    )
    db.commit()
    return detail(db, "interventions", obj, actor)


@router.post("/interventions", status_code=201)
def intervention_create(
    payload: S.InterventionInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    # gg0108: an intervention is always created from a validated inspection
    # (POST /api/hub/interventions), never on its own.
    raise HTTPException(
        410,
        "Une intervention se crée depuis une inspection validée (action « Créer une intervention »).",
    )


@router.patch("/interventions/{record_id}")
def intervention_update(
    record_id: int,
    payload: S.InterventionInput,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    return save_intervention(db, actor, payload, record_id)


@router.post("/interventions/{record_id}/progress")
def intervention_progress(
    record_id: int,
    payload: S.ProgressInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    obj = accessible(db, "interventions", record_id, actor)
    db.refresh(obj, with_for_update=True)
    if payload.status == "cancelled":
        raise HTTPException(422, "Utilisez l’annulation motivée.")
    if payload.status == "on_hold":
        W.hold_case(db, "interventions", obj, payload, actor)
    progress_intervention(db, obj, payload.status, payload.completion_report, actor)
    db.commit()
    return detail(db, "interventions", obj, actor)


@router.post("/{kind}/{record_id}/comments", status_code=201)
def add_comment(
    kind: str,
    record_id: int,
    payload: S.CommentInput,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if kind not in {"tickets", "interventions"}:
        raise HTTPException(404, "Ressource introuvable.")
    obj = accessible(db, kind, record_id, actor)
    if (kind == "tickets" and obj.status in {"resolved", "rejected"}) or (
        kind == "interventions" and obj.status == "closed"
    ):
        raise HTTPException(409, "Cette demande est fermée.")
    if kind == "tickets" and actor.role == "technician":
        raise HTTPException(403, "Utilisez les commentaires de l’intervention.")
    comment = Comment(
        author_id=actor.id,
        body=payload.body,
        visibility=payload.visibility,
        **{("ticket_id" if kind == "tickets" else "intervention_id"): obj.id},
    )
    if payload.visibility == "internal" and actor.role == "client":
        raise HTTPException(
            403, "Une note interne est réservée aux collaborateurs autorisés."
        )
    db.add(comment)
    if payload.visibility == "internal":
        notify_admins(db, "Note interne ajoutée", obj.title, kind, obj.id)
        if (
            kind == "interventions"
            and obj.technician_id
            and obj.technician_id != actor.id
        ):
            notify(
                db, obj.technician_id, "Note interne ajoutée", obj.title, kind, obj.id
            )
    elif kind == "tickets":
        if actor.id != obj.client_id:
            notify(
                db,
                obj.client_id,
                "Une réponse à votre signalement",
                obj.title,
                kind,
                obj.id,
                obj.apartment_id,
            )
        else:
            notify_admins(db, "Nouveau commentaire client", obj.title, kind, obj.id)
    else:
        notify_intervention(db, obj, "Un commentaire a été ajouté")
        if actor.role != "admin":
            notify_admins(
                db, "Nouveau commentaire d’intervention", obj.title, kind, obj.id
            )
    audit(db, actor, "Commentaire ajouté", kind, obj.id)
    db.commit()
    db.refresh(comment)
    return {
        "message": "Votre commentaire a été ajouté.",
        "id": comment.id,
        "visibility": comment.visibility,
    }


@router.post("/notifications/read-all")
def read_all(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    for notification in db.scalars(
        scoped_query("notifications", actor).where(Notification.read_at.is_(None))
    ):
        notification.read_at = now()
    db.commit()
    return {"message": "Toutes les notifications sont marquées comme lues."}


@router.get("/notifications/unread-count")
def unread_count(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    return {
        "count": count(
            db,
            scoped_query("notifications", actor).where(Notification.read_at.is_(None)),
        )
    }


@router.post("/notifications/{record_id}/read")
def read_notification(
    record_id: int, actor: User = Depends(current_user), db: Session = Depends(get_db)
):
    obj = accessible(db, "notifications", record_id, actor)
    obj.read_at = now()
    db.commit()
    return {"message": "Notification lue."}


@router.get("/reports/{record_id}/pdf")
def download_report(
    record_id: int, actor: User = Depends(current_user), db: Session = Depends(get_db)
):
    report = accessible(db, "reports", record_id, actor)
    return Response(
        build_pdf(db, report, actor),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="rapport-{report.inspection.reference}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/{kind}")
def list_records(
    kind: str,
    q: str = Query(default="", max_length=200),
    status: str = Query(default="", max_length=30),
    role: str = Query(default="", max_length=20),
    action: str = Query(default="", max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    from .business import action_filter

    query = action_filter(kind, scoped_query(kind, actor), action)
    model = MODELS[kind]
    if q.strip():
        fields = [
            getattr(model, name)
            for name in (
                "name",
                "code",
                "email",
                "reference",
                "title",
                "description",
                "address",
                "action",
                "body",
                "detail",
            )
            if hasattr(model, name)
        ]
        # Escape wildcard characters so searches behave literally.
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        matches = [f.ilike(pattern, escape="\\") for f in fields]
        if kind == "reports":
            matches.append(
                or_(
                    Report.snapshot["inspection"]["title"]
                    .as_string()
                    .ilike(pattern, escape="\\"),
                    Report.snapshot["inspection"]["reference"]
                    .as_string()
                    .ilike(pattern, escape="\\"),
                )
            )
        if kind == "purchases":
            matches.extend(
                [
                    Purchase.client.has(
                        or_(
                            User.name.ilike(pattern, escape="\\"),
                            User.email.ilike(pattern, escape="\\"),
                        )
                    ),
                    Purchase.apartment.has(
                        Apartment.reference.ilike(pattern, escape="\\")
                    ),
                ]
            )
        if kind == "apartments":
            matches.append(
                Apartment.building.has(
                    Building.residence.has(Residence.name.ilike(pattern, escape="\\"))
                )
            )
        if matches:
            query = query.where(or_(*matches))
    if status and hasattr(model, "status"):
        query = query.where(model.status == status)
    if role and kind == "users":
        query = query.where(User.role == role)
    total = count(db, query)
    rows = db.scalars(
        query.order_by(*_list_order(kind, model))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [serialize(db, kind, row, actor) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{kind}/{record_id}")
def get_detail(
    kind: str,
    record_id: int,
    actor: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return detail(db, kind, accessible(db, kind, record_id, actor), actor)


@router.delete("/{kind}/{record_id}")
def delete_record(
    kind: str,
    record_id: int,
    actor: User = Depends(administrator),
    db: Session = Depends(get_db),
):
    if kind not in {
        "residences",
        "buildings",
        "apartments",
        "inspections",
        "anomalies",
    }:
        raise HTTPException(
            405,
            "Cette ressource est conservée dans l’historique. Les comptes peuvent être désactivés.",
        )
    obj = accessible(db, kind, record_id, actor)
    if (kind == "inspections" and obj.published) or (
        kind == "anomalies" and obj.inspection.published
    ):
        raise HTTPException(409, "Retirez la publication avant toute suppression.")
    audit(db, actor, "Ressource supprimée", kind, obj.id)
    db.delete(obj)
    db.commit()
    return {"message": "La ressource a été supprimée."}
