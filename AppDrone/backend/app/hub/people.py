"""Client properties, client ↔ apartment associations and notifications."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Apartment,
    AppointmentResponse,
    AppointmentSlot,
    Building,
    ClientApartment,
    Inspection,
    Intervention,
    Notification,
    Purchase,
    User,
    inspection_apartments,
    now,
)
from ..security import administrator, current_user
from ..services import audit
from . import common, naming
from .interventions import ACTIVE, iso_utc, status_of

router = APIRouter(prefix="/hub", tags=["Clients et notifications"])


def _apartment_card(db: Session, apartment: Apartment, viewer: User) -> dict:
    inspections_q = select(Inspection).join(inspection_apartments, inspection_apartments.c.inspection_id == Inspection.id) \
        .where(inspection_apartments.c.apartment_id == apartment.id, Inspection.merged_into_id.is_(None),
               Inspection.source != "simulator")
    if viewer.role == "client":
        inspections_q = inspections_q.where(Inspection.published.is_(True))
    last = db.scalar(inspections_q.order_by(Inspection.scheduled_date.desc(), Inspection.id.desc()))
    upcoming = None
    candidates = db.scalars(select(Intervention).where(
        Intervention.recipients.any(Apartment.id == apartment.id)).order_by(Intervention.scheduled_start)).all()
    for iv in candidates:
        if status_of(iv) in ACTIVE + ("in_progress",) and iv.scheduled_start:
            if viewer.role == "client":
                proposed = db.scalar(select(AppointmentResponse.id).join(AppointmentSlot, AppointmentSlot.id == AppointmentResponse.slot_id)
                                     .where(AppointmentSlot.intervention_id == iv.id, AppointmentResponse.client_id == viewer.id))
                if not proposed:
                    continue
            upcoming = iv
            break
    owner = db.scalar(select(User).join(Purchase, Purchase.client_id == User.id).where(
        Purchase.apartment_id == apartment.id, Purchase.ended_at.is_(None)))
    building = apartment.building
    return {"id": apartment.id, "code": naming.apartment_token(apartment), "display_code": apartment.code,
            "reference": apartment.reference, "floor": apartment.floor, "floor_label": common.floor_label(apartment.floor),
            "surface": apartment.surface, "rooms": apartment.rooms,
            "building": {"id": building.id, "code": building.code, "name": building.name,
                         "residence": building.residence.name if building.residence else ""},
            "owner": {"id": owner.id, "name": owner.name} if owner and viewer.role == "admin" else None,
            "last_inspection": {"id": last.id, "title": last.title, "date": (last.completed_date or last.scheduled_date).isoformat()}
            if last else None,
            "next_intervention": {"id": upcoming.id, "title": upcoming.title, "start": iso_utc(upcoming.scheduled_start),
                                  "status": status_of(upcoming)} if upcoming else None}


@router.get("/me/properties")
def my_properties(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != "client":
        raise HTTPException(403, "Réservé aux clients.")
    ids = common.owned_apartment_ids(db, user)
    apartments = db.scalars(select(Apartment).where(Apartment.id.in_(ids or {-1}))).all()
    cards = [_apartment_card(db, a, user) for a in apartments]
    return sorted(cards, key=lambda c: (c["building"]["code"] or "", naming.apartment_number(db.get(Apartment, c["id"])) or 0))


def _client(db: Session, client_id: int) -> User:
    client = db.get(User, client_id)
    if client is None or client.role != "client":
        raise HTTPException(404, "Client introuvable.")
    return client


@router.get("/clients/{client_id}/apartments")
def client_apartments(client_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    client = _client(db, client_id)
    associated = set(db.scalars(select(ClientApartment.apartment_id).where(ClientApartment.client_id == client.id)))
    owned = set(db.scalars(select(Purchase.apartment_id).where(Purchase.client_id == client.id, Purchase.ended_at.is_(None))))
    apartments = db.scalars(select(Apartment).where(Apartment.id.in_((associated | owned) or {-1}))).all()
    cards = []
    for a in apartments:
        card = _apartment_card(db, a, actor)
        card["link"] = "owner" if a.id in owned else "associated"
        card["removable"] = a.id in associated and a.id not in owned
        cards.append(card)
    return sorted(cards, key=lambda c: (c["building"]["code"] or "", c["floor"], c["code"]))


@router.get("/apartments/search")
def search_apartments(q: str = Query("", max_length=60), building: int | None = None,
                      actor: User = Depends(administrator), db: Session = Depends(get_db)):
    query = select(Apartment).join(Building, Building.id == Apartment.building_id)
    if building:
        query = query.where(Apartment.building_id == building)
    rows = db.scalars(query.order_by(Building.code, Apartment.floor, Apartment.reference)).all()
    needle = q.strip().lower()
    out = []
    for a in rows:
        label = f"{a.building.code} {naming.apartment_token(a)} {a.code or ''} {a.reference} {a.building.name}".lower()
        if needle and needle not in label:
            continue
        occupants = db.scalars(select(User.name).join(ClientApartment, ClientApartment.client_id == User.id)
                               .where(ClientApartment.apartment_id == a.id)).all()
        owner = db.scalar(select(User.name).join(Purchase, Purchase.client_id == User.id)
                          .where(Purchase.apartment_id == a.id, Purchase.ended_at.is_(None)))
        out.append({"id": a.id, "code": naming.apartment_token(a), "reference": a.reference, "floor": a.floor,
                    "floor_label": common.floor_label(a.floor),
                    "building": {"id": a.building_id, "code": a.building.code, "name": a.building.name},
                    "owner": owner, "associated_clients": list(occupants)})
        if len(out) >= 200:
            break
    buildings = db.scalars(select(Building).order_by(Building.residence_id, Building.code)).all()
    return {"items": out, "buildings": [{"id": b.id, "code": b.code, "name": b.name,
                                         "residence": b.residence.name if b.residence else ""} for b in buildings]}


class AssociationSet(BaseModel):
    apartment_ids: list[int] = Field(default_factory=list, max_length=500)


@router.post("/clients/{client_id}/apartments")
def set_client_apartments(client_id: int, body: AssociationSet, actor: User = Depends(administrator),
                          db: Session = Depends(get_db)):
    client = _client(db, client_id)
    wanted = set(body.apartment_ids)
    if wanted and len(db.scalars(select(Apartment.id).where(Apartment.id.in_(wanted))).all()) != len(wanted):
        raise HTTPException(422, "Appartement inconnu.")
    owned = set(db.scalars(select(Purchase.apartment_id).where(Purchase.client_id == client.id, Purchase.ended_at.is_(None))))
    current = set(db.scalars(select(ClientApartment.apartment_id).where(ClientApartment.client_id == client.id)))
    removed = current - wanted - owned
    added = wanted - current - owned
    blocked = (current & owned) - wanted
    for apartment_id in removed:
        db.execute(ClientApartment.__table__.delete().where(ClientApartment.client_id == client.id,
                                                            ClientApartment.apartment_id == apartment_id))
    for apartment_id in sorted(added):
        db.add(ClientApartment(client_id=client.id, apartment_id=apartment_id, created_by_id=actor.id))
    audit(db, actor, "Appartements associés modifiés", "users", client.id,
          f"ajoutés={sorted(added)}; retirés={sorted(removed)}")
    db.commit()
    return {"added": sorted(added), "removed": sorted(removed),
            "kept_as_owner": sorted((owned & (current | wanted)) | blocked),
            "apartments": client_apartments(client.id, actor, db)}


# --------------------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(limit: int = Query(100, ge=1, le=300), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.id.desc()).limit(limit)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id,
                                                                           Notification.read_at.is_(None))) or 0
    return {"unread": unread, "items": [{"id": n.id, "title": n.title, "body": n.body, "category": n.category or "general",
                                         "link": n.link or _legacy_link(n), "read": n.read_at is not None,
                                         "created_at": iso_utc(n.created_at)} for n in rows]}


def _legacy_link(n: Notification) -> str:
    if n.resource_type in ("inspections", "interventions") and n.resource_id:
        return f"/app/{n.resource_type}/{n.resource_id}"
    return ""


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise HTTPException(404, "Notification introuvable.")
    n.read_at = n.read_at or now()
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
               .values(read_at=now()))
    db.commit()
    return {"ok": True}
