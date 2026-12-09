"""Access rules and serializers shared by the business inspection endpoints.

Every restriction is enforced here, server side: a client only reaches
published inspections of their own apartments and, inside them, validated
photos tied to those apartments; a technician only reaches the photos of the
interventions assigned to them; only an administrator validates.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..access import owned_ids
from ..models import (
    Apartment,
    Building,
    Intervention,
    Inspection,
    InspectionPhoto,
    Notification,
    Report,
    User,
    intervention_photos,
    intervention_technicians,
)
from . import naming

TYPE_LABELS = {"crack": "Fissure", "leakage": "Fuite", "abscission": "Décollement",
               "corrosion": "Corrosion", "bulge": "Gonflement"}
DEFECT_TYPES = tuple(TYPE_LABELS)


def owned_apartment_ids(db: Session, user: User) -> set[int]:
    return set(db.scalars(owned_ids(user)).all())


def technician_intervention_ids(user: User):
    return select(intervention_technicians.c.intervention_id).where(
        intervention_technicians.c.technician_id == user.id).union(
        select(Intervention.id).where(Intervention.technician_id == user.id))


def resolve_business(db: Session, inspection_id: int) -> Inspection:
    inspection = db.get(Inspection, inspection_id)
    if inspection is None:
        raise HTTPException(404, "Inspection introuvable.")
    seen = 0
    while inspection.merged_into_id and seen < 3:
        inspection = db.get(Inspection, inspection.merged_into_id)
        seen += 1
    return inspection


def inspection_for(db: Session, inspection_id: int, user: User) -> Inspection:
    inspection = resolve_business(db, inspection_id)
    if user.role == "admin":
        return inspection
    if user.role == "client" and inspection.published:
        owned = owned_apartment_ids(db, user)
        if owned & {a.id for a in inspection.apartments}:
            return inspection
    raise HTTPException(404, "Inspection introuvable ou non accessible.")


def visible_photos_query(db: Session, inspection: Inspection, user: User):
    q = select(InspectionPhoto).where(InspectionPhoto.inspection_id == inspection.id)
    if user.role == "client":
        owned = owned_apartment_ids(db, user)
        q = q.where(InspectionPhoto.apartment_id.in_(owned or {-1}),
                    InspectionPhoto.validation_status == "validated",
                    InspectionPhoto.association_status.in_(("certain", "corrected")))
    elif user.role != "admin":
        raise HTTPException(404, "Inspection introuvable ou non accessible.")
    return q.order_by(InspectionPhoto.sortie_index, InspectionPhoto.capture_order, InspectionPhoto.id)


def photo_for(db: Session, photo_id: int, user: User) -> InspectionPhoto:
    photo = db.get(InspectionPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Photographie introuvable.")
    if user.role == "admin":
        return photo
    if user.role == "client":
        inspection = db.get(Inspection, photo.inspection_id)
        owned = owned_apartment_ids(db, user)
        if (inspection and inspection.published and photo.apartment_id in owned
                and photo.validation_status == "validated" and photo.association_status in ("certain", "corrected")):
            return photo
    if user.role == "technician":
        allowed = db.scalar(select(intervention_photos.c.photo_id).where(
            intervention_photos.c.photo_id == photo.id,
            intervention_photos.c.intervention_id.in_(technician_intervention_ids(user))))
        if allowed:
            return photo
    raise HTTPException(404, "Photographie introuvable ou non accessible.")


def location_label(photo: InspectionPhoto) -> str:
    building = photo.building
    parts = [f"Bâtiment {building.code}" if building and building.code else (building.name if building else "Bâtiment")]
    if photo.apartment is not None and photo.association_status in ("certain", "corrected"):
        parts.append(f"appartement {naming.apartment_token(photo.apartment)}")
        parts.append(floor_label(photo.apartment.floor))
    else:
        if photo.facade_code:
            parts.append(f"façade {photo.facade_code[1:].lstrip('0') or '0'}")
        if photo.floor_code:
            parts.append(floor_label(int(photo.floor_code[1:])))
    return " · ".join(parts)


def floor_label(floor: int | None) -> str:
    if floor is None:
        return "étage inconnu"
    return "rez-de-chaussée" if floor == 0 else f"étage {floor}"


def photo_data(photo: InspectionPhoto, viewer: User) -> dict:
    admin = viewer.role == "admin"
    apartment = photo.apartment if photo.association_status in ("certain", "corrected") else None
    data = {
        "id": photo.id, "inspection_id": photo.inspection_id, "business_name": photo.business_name,
        "building_id": photo.building_id, "building_code": photo.building.code if photo.building else None,
        "apartment_id": apartment.id if apartment else None,
        "apartment_code": naming.apartment_token(apartment) if apartment else None,
        "floor": apartment.floor if apartment else (int(photo.floor_code[1:]) if photo.floor_code else None),
        "facade_code": photo.facade_code, "floor_code": photo.floor_code,
        "location": location_label(photo), "sortie_index": photo.sortie_index,
        "effective_status": photo.effective_status, "effective_types": photo.effective_types,
        "validation_status": photo.validation_status,
        "validated_at": photo.validated_at.isoformat() if photo.validated_at else None,
        "validated_by": photo.validated_by.name if photo.validated_by else None,
    }
    if admin:
        data |= {
            "association_status": photo.association_status, "apartment_candidates": photo.apartment_candidates or [],
            "proposed_status": photo.proposed_status, "proposed_types": photo.proposed_types or [],
            "proposed_source": photo.proposed_source, "proposed_reason": (photo.proposed_detail or {}).get("reason", ""),
            "final_status": photo.final_status, "final_types": photo.final_types or [], "note": photo.note,
            "run_id": photo.run_id, "original_filename": photo.attachment.filename if photo.attachment else None,
            "image_sha256": photo.image_sha256,
        }
    return data


def validation_state(total: int, validated: int, published: bool) -> str:
    if not total:
        # Nothing to validate (manual inspection without photographs).
        return "published" if published else "no_photos"
    if published and validated == total:
        return "published"
    if total and validated == total:
        return "validated"
    if validated:
        return "in_progress"
    return "to_validate"


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def notify(db: Session, user_id: int, title: str, body: str, category: str, link: str,
           resource_type: str, resource_id: int) -> None:
    db.add(Notification(user_id=user_id, title=title[:200], body=body, category=category, link=link[:300],
                        resource_type=resource_type, resource_id=resource_id))


def admins(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "admin", User.active.is_(True))))


def latest_report(db: Session, inspection_id: int) -> Report | None:
    return db.scalar(select(Report).where(Report.inspection_id == inspection_id).order_by(Report.version.desc()))


def building_codes(db: Session, ids) -> list[dict]:
    rows = db.scalars(select(Building).where(Building.id.in_(set(ids) or {-1}))).all()
    return [{"id": b.id, "code": b.code, "name": b.name, "reference": b.reference}
            for b in sorted(rows, key=lambda b: (len(b.code or ""), b.code or ""))]


def apartment_rows(apartments: list[Apartment]) -> list[dict]:
    return [{"id": a.id, "code": naming.apartment_token(a), "building_id": a.building_id,
             "building_code": a.building.code if a.building else None, "floor": a.floor, "reference": a.reference}
            for a in sorted(apartments, key=lambda a: ((a.building.code if a.building else ""), naming.apartment_number(a) or 0))]


def any_of(*clauses):
    return or_(*clauses)
