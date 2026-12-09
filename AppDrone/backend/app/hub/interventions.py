"""Interventions created from a validated inspection.

* Always tied to an inspection and to confirmed anomalies (validated photos).
* Buildings, apartments and clients come from the selected photos; clients
  whose units are not concerned are never notified, and a client owning
  several concerned units receives one notification.
* Appointment: one slot at a time; each concerned client answers the active
  slot. A postponement request never moves the appointment; a new slot makes
  the previous answers history (they do not count for the new slot).
* Statuses: pending_confirmation, postpone_requested, planned, in_progress,
  completed, cancelled. « Late » is computed, never stored.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Apartment,
    AppointmentResponse,
    AppointmentSlot,
    CaseEvent,
    Inspection,
    InspectionPhoto,
    Intervention,
    StatusChange,
    User,
    intervention_photos,
    intervention_technicians,
    now,
)
from ..security import administrator, current_user
from ..services import audit, owners
from . import common, naming

router = APIRouter(prefix="/hub", tags=["Interventions"])
ACTIVE = ("pending_confirmation", "postpone_requested", "planned")
LEGACY_MAP = {"to_schedule": "pending_confirmation", "on_hold": "pending_confirmation", "closed": "completed"}
STATUS_LABELS = {"pending_confirmation": "En attente de confirmation", "postpone_requested": "Report demandé",
                 "planned": "Planifiée", "in_progress": "En cours", "completed": "Terminée", "cancelled": "Annulée"}


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(os.environ.get("TZ") or "Africa/Casablanca")
    except Exception:  # pragma: no cover
        return ZoneInfo("UTC")


def to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=_tz())
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def iso_utc(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value else None


def local_text(value: datetime | None) -> str:
    if not value:
        return "—"
    local = value.replace(tzinfo=timezone.utc).astimezone(_tz())
    return local.strftime("%d/%m/%Y à %H:%M")


def status_of(iv: Intervention) -> str:
    return LEGACY_MAP.get(iv.status, iv.status)


def is_late(iv: Intervention, at: datetime | None = None) -> bool:
    at = at or now()
    status = status_of(iv)
    if status in ("completed", "cancelled"):
        return False
    if status in ACTIVE:
        return bool(iv.scheduled_start and iv.scheduled_start < at)
    if status == "in_progress":
        return bool(iv.scheduled_end and iv.scheduled_end < at)
    return False


def technicians_of(db: Session, iv: Intervention) -> list[User]:
    ids = set(db.scalars(select(intervention_technicians.c.technician_id).where(
        intervention_technicians.c.intervention_id == iv.id)).all())
    if iv.technician_id:
        ids.add(iv.technician_id)
    return list(db.scalars(select(User).where(User.id.in_(ids or {-1})).order_by(User.name)))


def active_slot(db: Session, iv: Intervention) -> AppointmentSlot | None:
    return db.scalar(select(AppointmentSlot).where(AppointmentSlot.intervention_id == iv.id,
                                                   AppointmentSlot.active.is_(True)).order_by(AppointmentSlot.id.desc()))


def photos_of(db: Session, iv: Intervention) -> list[InspectionPhoto]:
    return list(db.scalars(select(InspectionPhoto).join(intervention_photos, intervention_photos.c.photo_id == InspectionPhoto.id)
                           .where(intervention_photos.c.intervention_id == iv.id).order_by(InspectionPhoto.id)))


def scoped(db: Session, user: User):
    q = select(Intervention)
    if user.role == "admin":
        return q
    if user.role == "technician":
        return q.where(Intervention.id.in_(common.technician_intervention_ids(user)))
    owned = common.owned_apartment_ids(db, user) or {-1}
    # A client sees an intervention once a slot was proposed to them, or a legacy one on their units.
    proposed = select(AppointmentSlot.intervention_id).join(AppointmentResponse, AppointmentResponse.slot_id == AppointmentSlot.id) \
        .where(AppointmentResponse.client_id == user.id)
    legacy = or_(Intervention.apartment_id.in_(owned), Intervention.recipients.any(Apartment.id.in_(owned)))
    return q.where(or_(Intervention.id.in_(proposed), (Intervention.inspection_id.is_(None)) & legacy))


def get_for(db: Session, iv_id: int, user: User, lock: bool = False) -> Intervention:
    q = scoped(db, user).where(Intervention.id == iv_id)
    if lock and db.get_bind().dialect.name == "postgresql":
        q = q.with_for_update()
    iv = db.scalar(q)
    if iv is None:
        raise HTTPException(404, "Intervention introuvable ou non accessible.")
    return iv


def _client_apartments(db: Session, iv: Intervention, user: User) -> set[int]:
    owned = common.owned_apartment_ids(db, user)
    concerned = {a.id for a in iv.recipients} | ({iv.apartment_id} if iv.apartment_id else set())
    return owned & concerned


def intervention_summary(db: Session, iv: Intervention, user: User) -> dict:
    slot = active_slot(db, iv)
    responses = slot.responses if slot else []
    apartments = iv.recipients or ([iv.apartment] if iv.apartment else [])
    if user.role == "client":
        mine = _client_apartments(db, iv, user)
        apartments = [a for a in apartments if a.id in mine]
    inspection = db.get(Inspection, iv.inspection_id) if iv.inspection_id else None
    data = {
        "id": iv.id, "reference": iv.reference, "title": iv.title, "status": status_of(iv),
        "status_label": STATUS_LABELS.get(status_of(iv), iv.status), "late": is_late(iv),
        "start": iso_utc(iv.scheduled_start), "end": iso_utc(iv.scheduled_end),
        "date": iv.scheduled_date.isoformat() if iv.scheduled_date else None,
        "building": {"id": iv.building_id, "code": iv.building.code if iv.building else None},
        "apartments": common.apartment_rows(apartments),
        "inspection": {"id": inspection.id, "title": inspection.title, "reference": inspection.reference} if inspection else None,
        "technicians": [{"id": t.id, "name": t.name} for t in technicians_of(db, iv)],
        "lock_version": iv.lock_version, "legacy": iv.inspection_id is None,
        "responses": {"total": len(responses), "accepted": sum(1 for r in responses if r.response == "accepted"),
                      "pending": sum(1 for r in responses if r.response == "pending"),
                      "postpone": sum(1 for r in responses if r.response == "postpone_requested")},
    }
    if user.role == "client":
        mine = next((r for r in responses if r.client_id == user.id), None)
        data["my_response"] = _response_data(mine) if mine else None
        data["responses"] = None
    return data


def _response_data(r: AppointmentResponse) -> dict:
    return {"id": r.id, "client_id": r.client_id, "client": r.client.name if r.client else None, "response": r.response,
            "reason": r.reason, "proposed_start": iso_utc(r.proposed_start), "proposed_end": iso_utc(r.proposed_end),
            "responded_at": iso_utc(r.responded_at), "apartment_ids": r.apartment_ids}


def recompute(db: Session, iv: Intervention) -> None:
    if status_of(iv) in ("in_progress", "completed", "cancelled"):
        return
    slot = active_slot(db, iv)
    responses = slot.responses if slot else []
    if any(r.response == "postpone_requested" for r in responses):
        new = "postpone_requested"
    elif all(r.response == "accepted" for r in responses):
        new = "planned"
    else:
        new = "pending_confirmation"
    iv.status = new
    iv.appointment_status = {"planned": "confirmed", "postpone_requested": "postponed"}.get(new, "proposed")


def _change(db: Session, iv: Intervention, actor: User, new: str, reason: str = "") -> None:
    previous = iv.status
    if previous == new:
        return
    db.add(StatusChange(intervention_id=iv.id, actor_id=actor.id, previous_status=previous, new_status=new, reason=reason))
    iv.status = new


def _event(db: Session, iv: Intervention, actor: User | None, action: str, payload: dict, visibility="public") -> None:
    db.add(CaseEvent(resource_type="interventions", resource_id=iv.id, actor_id=actor.id if actor else None,
                     action=action, payload=payload, visibility=visibility))


def _place(db: Session, iv: Intervention, apartment_ids=None) -> str:
    building = f"Bâtiment {iv.building.code}" if iv.building and iv.building.code else "Bâtiment"
    apartments = [a for a in iv.recipients if apartment_ids is None or a.id in apartment_ids]
    if apartments:
        return building + " — " + ", ".join(naming.apartment_token(a) for a in apartments)
    return building + " (parties communes / façade)"


def _notify_clients(db: Session, iv: Intervention, slot: AppointmentSlot, title: str, category: str, intro: str) -> int:
    inspection = db.get(Inspection, iv.inspection_id) if iv.inspection_id else None
    for response in slot.responses:
        body = (f"{intro} Inspection : {inspection.title if inspection else '—'}. Lieu : {_place(db, iv, set(response.apartment_ids))}. "
                f"Créneau : {local_text(slot.start_at)} – {local_text(slot.end_at)[-5:]}. Merci d’accepter ou de demander un report.")
        common.notify(db, response.client_id, title, body, category, f"/app/interventions/{iv.id}", "interventions", iv.id)
    return len(slot.responses)


def _notify_technicians(db: Session, iv: Intervention, title: str, body: str, category: str, exclude: int | None = None) -> None:
    for tech in technicians_of(db, iv):
        if tech.id != exclude:
            common.notify(db, tech.id, title, body, category, f"/app/interventions/{iv.id}", "interventions", iv.id)


def _new_slot(db: Session, iv: Intervention, start: datetime, end: datetime, actor: User, reason: str) -> AppointmentSlot:
    for old in db.scalars(select(AppointmentSlot).where(AppointmentSlot.intervention_id == iv.id, AppointmentSlot.active.is_(True))):
        old.active, old.superseded_at = False, now()
    slot = AppointmentSlot(intervention_id=iv.id, start_at=start, end_at=end, active=True, reason=reason,
                           created_by_id=actor.id)
    db.add(slot)
    db.flush()
    by_client: dict[int, list[int]] = {}
    for pair in owners(db, [a.id for a in iv.recipients]):
        by_client.setdefault(pair.client_id, []).append(pair.apartment_id)
    for client_id, apartment_ids in sorted(by_client.items()):
        db.add(AppointmentResponse(slot_id=slot.id, client_id=client_id, apartment_ids=sorted(apartment_ids)))
    db.flush()
    db.refresh(slot)
    iv.scheduled_start, iv.scheduled_end = start, end
    iv.scheduled_date = start.date()
    return slot


# --------------------------------------------------------------------------- read
@router.get("/interventions")
def list_interventions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(scoped(db, user).order_by(Intervention.scheduled_start.desc().nulls_last(), Intervention.id.desc())).all()
    return [intervention_summary(db, iv, user) for iv in rows]


@router.get("/interventions/{iv_id}")
def intervention_detail(iv_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    iv = get_for(db, iv_id, user)
    data = intervention_summary(db, iv, user)
    data["instructions"] = iv.description if user.role != "client" else ""
    data["access_instructions"] = iv.access_instructions
    data["cancellation_reason"] = iv.cancellation_reason
    data["started_at"], data["finished_at"] = iso_utc(iv.started_at), iso_utc(iv.finished_at)
    photos = photos_of(db, iv)
    if user.role == "client":
        mine = _client_apartments(db, iv, user)
        inspection = db.get(Inspection, iv.inspection_id) if iv.inspection_id else None
        photos = [p for p in photos if p.apartment_id in mine and inspection is not None and inspection.published]
    data["anomalies"] = [common.photo_data(p, user) | {"types": p.final_types or []} for p in photos]
    slots = db.scalars(select(AppointmentSlot).where(AppointmentSlot.intervention_id == iv.id).order_by(AppointmentSlot.id.desc())).all()
    data["slots"] = []
    for slot in slots:
        responses = slot.responses
        if user.role == "client":
            responses = [r for r in responses if r.client_id == user.id]
        data["slots"].append({"id": slot.id, "start": iso_utc(slot.start_at), "end": iso_utc(slot.end_at),
                              "active": slot.active, "reason": slot.reason, "created_at": iso_utc(slot.created_at),
                              "responses": [_response_data(r) for r in responses] if user.role != "technician" else []})
    changes = db.scalars(select(StatusChange).where(StatusChange.intervention_id == iv.id).order_by(StatusChange.id.desc())).all()
    data["history"] = [{"at": iso_utc(c.created_at), "actor": c.actor.name if c.actor else None,
                        "previous": status_of_value(c.previous_status), "new": status_of_value(c.new_status),
                        "reason": c.reason} for c in changes]
    data["can"] = {
        "respond": user.role == "client" and status_of(iv) in ("pending_confirmation", "postpone_requested", "planned"),
        "reschedule": user.role == "admin" and status_of(iv) in ACTIVE,
        "start": user.role in ("technician", "admin") and status_of(iv) == "planned",
        "complete": user.role in ("technician", "admin") and status_of(iv) == "in_progress",
        "cancel": user.role in ("technician", "admin") and status_of(iv) in ACTIVE + ("in_progress",),
    }
    return data


def status_of_value(value: str | None) -> str | None:
    return LEGACY_MAP.get(value, value) if value else value


def _taken(db: Session, photo_ids: list[int]) -> dict[int, str]:
    """Confirmed anomalies already handled by a non-cancelled intervention (photo id -> reference)."""
    taken: dict[int, str] = {}
    for row in db.execute(select(intervention_photos.c.photo_id, Intervention.reference, Intervention.status)
                          .join(Intervention, Intervention.id == intervention_photos.c.intervention_id)
                          .where(intervention_photos.c.photo_id.in_(photo_ids or [-1]))):
        if row.status != "cancelled":
            taken[row.photo_id] = row.reference
    return taken


def _confirmed(db: Session, inspection_ids: list[int]):
    return db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id.in_(inspection_ids or [-1]),
                                                    InspectionPhoto.validation_status == "validated",
                                                    InspectionPhoto.final_status == "defect")
                      .order_by(InspectionPhoto.building_id, InspectionPhoto.business_name)).all()


def _validation_state(db: Session, inspection: Inspection, actor: User) -> str:
    from .inspections import _photo_rows, _summary
    return _summary(db, inspection, _photo_rows(db, [inspection.id], actor), actor)["validation_state"]


def _scope(db: Session, photos) -> dict:
    """Buildings, apartments and clients concerned by confirmed anomalies."""
    apartments = sorted({p.apartment for p in photos if p.apartment_id and p.association_status in ("certain", "corrected")},
                        key=lambda a: a.id)
    client_ids = sorted({c.client_id for c in owners(db, [a.id for a in apartments])})
    clients = db.scalars(select(User).where(User.id.in_(client_ids or [-1])).order_by(User.name)).all()
    return {"buildings": common.building_codes(db, {p.building_id for p in photos if p.building_id}),
            "apartments": common.apartment_rows(apartments),
            "clients": [{"id": c.id, "name": c.name} for c in clients],
            "types": sorted({t for p in photos for t in (p.final_types or [])})}


@router.get("/intervention-candidates")
def intervention_candidates(actor: User = Depends(administrator), db: Session = Depends(get_db)):
    """Validated inspections whose confirmed anomalies can still be handled by an intervention."""
    from .inspections import STATE_LABELS, _business_query
    inspections = {i.id: i for i in db.scalars(_business_query(db, actor)).all()}
    by_insp: dict[int, list] = {}
    for p in _confirmed(db, list(inspections)):
        by_insp.setdefault(p.inspection_id, []).append(p)
    taken = _taken(db, [p.id for photos in by_insp.values() for p in photos])
    rows = []
    for iid, photos in by_insp.items():
        inspection = inspections[iid]
        state = _validation_state(db, inspection, actor)
        if state not in ("validated", "published"):
            continue
        available = [p for p in photos if p.id not in taken]
        date = inspection.completed_date or inspection.scheduled_date
        rows.append({"id": inspection.id, "reference": inspection.reference, "title": inspection.title,
                     "date": date.isoformat() if date else None, "state": state, "state_label": STATE_LABELS[state],
                     "confirmed": len(photos), "available": len(available), **_scope(db, available or photos)})
    rows.sort(key=lambda r: r["date"] or "", reverse=True)
    rows.sort(key=lambda r: r["available"] == 0)
    return rows


@router.get("/inspections/{inspection_id}/intervention-options")
def intervention_options(inspection_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    inspection = common.resolve_business(db, inspection_id)
    photos = _confirmed(db, [inspection.id])
    taken = _taken(db, [p.id for p in photos])
    technicians = db.scalars(select(User).where(User.role == "technician", User.active.is_(True)).order_by(User.name)).all()
    anomalies = []
    for p in photos:
        clients = owners(db, [p.apartment_id]) if p.apartment_id and p.association_status in ("certain", "corrected") else []
        anomalies.append(common.photo_data(p, actor) | {"types": p.final_types or [], "already_in": taken.get(p.id),
                                                       "client_count": len({c.client_id for c in clients})})
    state = _validation_state(db, inspection, actor)
    return {"inspection": {"id": inspection.id, "title": inspection.title, "reference": inspection.reference,
                           "validated": state in ("validated", "published"), **_scope(db, photos)},
            "anomalies": anomalies,
            "technicians": [{"id": t.id, "name": t.name, "specialty": t.specialty} for t in technicians]}


# --------------------------------------------------------------------------- create & reschedule
class CreateIntervention(BaseModel):
    inspection_id: int
    photo_ids: list[int] = Field(min_length=1, max_length=500)
    technician_ids: list[int] = Field(min_length=1, max_length=20)
    start: datetime
    end: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=24 * 60)
    instructions: str = Field(default="", max_length=4000)
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")


def _window(start: datetime, end: datetime | None, minutes: int | None) -> tuple[datetime, datetime]:
    start_utc = to_utc(start)
    if end is not None:
        end_utc = to_utc(end)
    elif minutes:
        end_utc = start_utc + timedelta(minutes=minutes)
    else:
        raise HTTPException(422, "Indiquez l’heure de fin ou la durée prévue.")
    if end_utc <= start_utc:
        raise HTTPException(422, "La fin doit être postérieure au début.")
    if start_utc < now() - timedelta(minutes=5):
        raise HTTPException(422, "Le créneau proposé est déjà passé.")
    return start_utc, end_utc


@router.post("/interventions", status_code=201)
def create_intervention(body: CreateIntervention, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    inspection = common.resolve_business(db, body.inspection_id)
    photos = db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == inspection.id,
                                                      InspectionPhoto.id.in_(body.photo_ids))).all()
    if len(photos) != len(set(body.photo_ids)):
        raise HTTPException(422, "Certaines anomalies n’appartiennent pas à cette inspection.")
    if any(p.validation_status != "validated" or p.final_status != "defect" for p in photos):
        raise HTTPException(422, "Seules les anomalies confirmées par un administrateur peuvent être traitées.")
    if _validation_state(db, inspection, actor) not in ("validated", "published"):
        raise HTTPException(409, "Validez l’inspection avant de créer une intervention.")
    # One active intervention per anomaly: also absorbs a double submission.
    taken = _taken(db, [p.id for p in photos])
    if taken:
        raise HTTPException(409, "Ces anomalies sont déjà traitées par l’intervention "
                            + ", ".join(sorted(set(taken.values()))) + ".")
    technicians = db.scalars(select(User).where(User.id.in_(set(body.technician_ids)), User.role == "technician",
                                                User.active.is_(True))).all()
    if len(technicians) != len(set(body.technician_ids)):
        raise HTTPException(422, "Technicien inconnu ou inactif.")
    building_ids = {p.building_id for p in photos}
    if len(building_ids) > 1:
        raise HTTPException(422, "Sélectionnez des anomalies d’un même bâtiment : créez une intervention par bâtiment.")
    start, end = _window(body.start, body.end, body.duration_minutes)
    apartments = sorted({p.apartment for p in photos if p.apartment_id and p.association_status in ("certain", "corrected")},
                        key=lambda a: a.id)
    from ..api import reference
    types = sorted({common.TYPE_LABELS[t] for p in photos for t in (p.final_types or [])})
    building = photos[0].building
    title = f"Réparation — Bâtiment {building.code}"
    if apartments:
        title += " (" + ", ".join(naming.apartment_token(a) for a in apartments) + ")"
    title += " : " + ", ".join(types)
    iv = Intervention(reference=reference("INT"), title=title[:200], building_id=building.id,
                      apartment_id=apartments[0].id if len(apartments) == 1 else None,
                      inspection_id=inspection.id, technician_id=technicians[0].id,
                      description=body.instructions, priority=body.priority, status="pending_confirmation",
                      appointment_status="proposed", location=_place_text(building, apartments), recipients=apartments,
                      lock_version=0)
    db.add(iv)
    db.flush()
    for tech in technicians:
        db.execute(intervention_technicians.insert().values(intervention_id=iv.id, technician_id=tech.id))
    for photo in photos:
        db.execute(intervention_photos.insert().values(intervention_id=iv.id, photo_id=photo.id))
    db.add(StatusChange(intervention_id=iv.id, actor_id=actor.id, previous_status=None, new_status="pending_confirmation",
                        reason="Création depuis l’inspection " + inspection.reference))
    slot = _new_slot(db, iv, start, end, actor, "Proposition initiale")
    recompute(db, iv)
    if iv.status != "pending_confirmation":
        db.add(StatusChange(intervention_id=iv.id, actor_id=actor.id, previous_status="pending_confirmation",
                            new_status=iv.status, reason="Aucun client concerné à consulter"))
    _event(db, iv, actor, "created", {"slot_id": slot.id, "photos": [p.id for p in photos]})
    clients = _notify_clients(db, iv, slot, "Proposition de rendez-vous", "intervention_proposed",
                              "Une intervention est proposée pour votre logement.")
    techs = ", ".join(t.name for t in technicians)
    _notify_technicians(db, iv, "Nouvelle intervention affectée",
                        f"{iv.title}. Inspection : {inspection.title}. Lieu : {_place(db, iv)}. "
                        f"Créneau : {local_text(start)} – {local_text(end)[-5:]}. Équipe : {techs}.", "intervention_assigned")
    audit(db, actor, "Intervention créée", "interventions", iv.id,
          f"inspection={inspection.id}; anomalies={len(photos)}; techniciens={len(technicians)}; clients={clients}")
    db.commit()
    return intervention_summary(db, iv, actor) | {"clients_notified": clients}


def _place_text(building, apartments) -> str:
    text = f"Bâtiment {building.code}"
    if apartments:
        text += " — " + ", ".join(naming.apartment_token(a) for a in apartments)
    return text[:200]


class Reschedule(BaseModel):
    start: datetime
    end: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=24 * 60)
    reason: str = Field(default="", max_length=1000)
    lock_version: int


def _check_version(iv: Intervention, version: int) -> None:
    if iv.lock_version != version:
        raise HTTPException(409, "L’intervention a été modifiée entre-temps. Rechargez la page avant de réessayer.")
    iv.lock_version += 1


@router.post("/interventions/{iv_id}/reschedule")
def reschedule(iv_id: int, body: Reschedule, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    iv = get_for(db, iv_id, actor, lock=True)
    if status_of(iv) not in ACTIVE:
        raise HTTPException(409, "Le rendez-vous ne peut plus être modifié dans cet état.")
    _check_version(iv, body.lock_version)
    start, end = _window(body.start, body.end, body.duration_minutes)
    previous = status_of(iv)
    slot = _new_slot(db, iv, start, end, actor, body.reason or "Nouveau créneau")
    recompute(db, iv)
    new = iv.status
    iv.status = previous
    _change(db, iv, actor, new, "Nouveau créneau proposé" + (f" : {body.reason}" if body.reason else ""))
    _event(db, iv, actor, "rescheduled", {"slot_id": slot.id, "reason": body.reason})
    _notify_clients(db, iv, slot, "Créneau modifié", "slot_changed",
                    "Le rendez-vous a été modifié" + (f" ({body.reason})" if body.reason else "") + ".")
    _notify_technicians(db, iv, "Créneau modifié", f"{iv.title} : nouveau créneau le {local_text(start)}.", "slot_changed")
    audit(db, actor, "Créneau modifié", "interventions", iv.id, f"{start.isoformat()} → {end.isoformat()}")
    db.commit()
    return intervention_detail(iv.id, actor, db)


class Respond(BaseModel):
    response: str = Field(pattern="^(accept|postpone)$")
    reason: str = Field(default="", max_length=1000)
    proposed_start: datetime | None = None
    proposed_end: datetime | None = None


@router.post("/interventions/{iv_id}/respond")
def respond(iv_id: int, body: Respond, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Seul un client concerné répond à une proposition de rendez-vous.")
    iv = get_for(db, iv_id, user, lock=True)
    if status_of(iv) not in ACTIVE:
        raise HTTPException(409, "Cette intervention n’attend plus de réponse.")
    slot = active_slot(db, iv)
    mine = next((r for r in (slot.responses if slot else []) if r.client_id == user.id), None)
    if mine is None:
        raise HTTPException(404, "Aucune proposition en attente pour vous sur ce créneau.")
    if body.response == "postpone":
        if len(body.reason.strip()) < 3:
            raise HTTPException(422, "Indiquez le motif du report.")
        mine.response, mine.reason = "postpone_requested", body.reason.strip()
        mine.proposed_start = to_utc(body.proposed_start) if body.proposed_start else None
        mine.proposed_end = to_utc(body.proposed_end) if body.proposed_end else None
    else:
        mine.response, mine.reason, mine.proposed_start, mine.proposed_end = "accepted", "", None, None
    mine.responded_at = now()
    previous = status_of(iv)
    recompute(db, iv)
    new = iv.status
    iv.status = previous
    _change(db, iv, user, new, "Réponse client : " + ("report demandé" if body.response == "postpone" else "créneau accepté"))
    iv.lock_version += 1
    _event(db, iv, user, "client_response", {"slot_id": slot.id, "response": mine.response, "reason": mine.reason})
    if body.response == "postpone":
        proposal = f" Créneau souhaité : {local_text(mine.proposed_start)}." if mine.proposed_start else ""
        for admin in common.admins(db):
            common.notify(db, admin.id, "Demande de report", f"{user.name} demande le report de {iv.reference} ({iv.title}). "
                          f"Motif : {mine.reason}.{proposal}", "postpone_requested", f"/app/interventions/{iv.id}",
                          "interventions", iv.id)
    else:
        for admin in common.admins(db):
            common.notify(db, admin.id, "Créneau accepté", f"{user.name} a accepté le créneau de {iv.reference}.",
                          "slot_accepted", f"/app/interventions/{iv.id}", "interventions", iv.id)
        if iv.status == "planned":
            _notify_technicians(db, iv, "Rendez-vous confirmé", f"{iv.title} : tous les clients ont confirmé le créneau du "
                                f"{local_text(iv.scheduled_start)}.", "slot_confirmed")
    audit(db, user, "Réponse au rendez-vous", "interventions", iv.id, mine.response)
    db.commit()
    return intervention_detail(iv.id, user, db)


class StatusUpdate(BaseModel):
    action: str = Field(pattern="^(start|complete|cancel)$")
    reason: str = Field(default="", max_length=1000)
    lock_version: int


@router.post("/interventions/{iv_id}/status")
def update_status(iv_id: int, body: StatusUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role not in ("technician", "admin"):
        raise HTTPException(403, "Action réservée aux techniciens affectés et à l’administrateur.")
    iv = get_for(db, iv_id, user, lock=True)
    current = status_of(iv)
    allowed = {"start": ("planned",), "complete": ("in_progress",), "cancel": ACTIVE + ("in_progress",)}[body.action]
    if current not in allowed:
        raise HTTPException(409, f"Transition impossible depuis l’état « {STATUS_LABELS.get(current, current)} ».")
    if body.action == "cancel" and len(body.reason.strip()) < 5:
        raise HTTPException(422, "Le motif d’annulation est obligatoire (5 caractères minimum).")
    _check_version(iv, body.lock_version)
    new = {"start": "in_progress", "complete": "completed", "cancel": "cancelled"}[body.action]
    iv.status = current  # legacy statuses are normalised in history
    _change(db, iv, user, new, body.reason.strip())
    if new == "in_progress":
        iv.started_at = now()
    elif new == "completed":
        iv.finished_at = now()
    else:
        iv.cancellation_reason = body.reason.strip()
        iv.appointment_status = "cancelled"
    _event(db, iv, user, f"status_{new}", {"reason": body.reason.strip(), "previous": current})
    link = f"/app/interventions/{iv.id}"
    if new == "cancelled":
        for admin in common.admins(db):
            if admin.id != user.id:
                common.notify(db, admin.id, "Intervention annulée", f"{iv.reference} annulée par {user.name}. Motif : {iv.cancellation_reason}",
                              "intervention_cancelled", link, "interventions", iv.id)
        _notify_technicians(db, iv, "Intervention annulée", f"{iv.title}. Motif : {iv.cancellation_reason}",
                            "intervention_cancelled", exclude=user.id)
    if new in ("cancelled", "completed"):
        slot = active_slot(db, iv)
        title = "Intervention annulée" if new == "cancelled" else "Intervention terminée"
        for response in (slot.responses if slot else []):
            body_text = f"{iv.title} — {_place(db, iv, set(response.apartment_ids))}."
            if new == "cancelled":
                body_text += f" Motif : {iv.cancellation_reason}"
            common.notify(db, response.client_id, title, body_text, f"intervention_{new}", link, "interventions", iv.id)
        if new == "completed":
            for admin in common.admins(db):
                if admin.id != user.id:
                    common.notify(db, admin.id, "Intervention terminée", f"{iv.reference} terminée par {user.name}.",
                                  "intervention_completed", link, "interventions", iv.id)
    audit(db, user, f"Intervention {STATUS_LABELS[new].lower()}", "interventions", iv.id, f"{current} → {new}; {body.reason}")
    db.commit()
    return intervention_detail(iv.id, user, db)


# --------------------------------------------------------------------------- technician dashboard
@router.get("/technician/stats")
def technician_stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "technician":
        raise HTTPException(403, "Tableau de bord réservé aux techniciens.")
    rows = db.scalars(scoped(db, user)).all()
    at = now()
    categories = {"completed": 0, "in_progress": 0, "late": 0, "planned": 0, "cancelled": 0}
    statuses = {"completed": 0, "in_progress": 0, "planned": 0, "cancelled": 0}
    late = 0
    upcoming = []
    for iv in rows:
        status = status_of(iv)
        bucket = "planned" if status in ACTIVE else status
        if bucket in statuses:
            statuses[bucket] += 1
        if is_late(iv, at):
            late += 1
            categories["late"] += 1
        elif bucket in categories:
            categories[bucket] += 1
        if status in ACTIVE + ("in_progress",):
            upcoming.append(iv)
    upcoming.sort(key=lambda iv: iv.scheduled_start or datetime.max)
    return {"total": len(rows), "statuses": statuses, "late": late, "chart": categories,
            "next": [intervention_summary(db, iv, user) for iv in upcoming[:5]]}
