"""Business inspections: list with dynamic filters, detail, photo validation,
sortie videos and versioned PDF reports."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..access import scoped_query
from ..config import settings
from ..database import get_db
from ..models import (
    Apartment,
    Inspection,
    InspectionPhoto,
    Intervention,
    PhotoClassificationEvent,
    Report,
    User,
    now,
)
from ..security import administrator, current_user
from ..services import audit, owners
from . import common, naming, pdf
from .common import DEFECT_TYPES, TYPE_LABELS
from .sync import MISSION_SOURCE, assign_name, refresh_business_inspection

router = APIRouter(prefix="/hub", tags=["Inspections"])
STATE_LABELS = {"no_photos": "Sans photographie", "to_validate": "À valider", "in_progress": "Validation en cours",
                "ready": "Prête à être validée", "validated": "Validée", "published": "Rapport publié"}
REPORT_LABELS = {"none": "Aucun rapport", "generated": "Généré, non publié", "published": "Publié",
                 "outdated": "À actualiser", "superseded": "Version remplacée"}


# --------------------------------------------------------------------------- list
def _business_query(db: Session, user: User):
    q = select(Inspection).where(Inspection.merged_into_id.is_(None), Inspection.source != "simulator")
    if user.role == "admin":
        return q
    if user.role == "client":
        owned = common.owned_apartment_ids(db, user)
        return q.where(Inspection.published.is_(True), Inspection.apartments.any(Apartment.id.in_(owned or {-1})))
    raise HTTPException(403, "Les inspections sont consultées depuis vos interventions.")


def _photo_rows(db: Session, inspection_ids: list[int], user: User):
    q = select(InspectionPhoto).where(InspectionPhoto.inspection_id.in_(inspection_ids or [-1]))
    if user.role == "client":
        owned = common.owned_apartment_ids(db, user)
        q = q.where(InspectionPhoto.apartment_id.in_(owned or {-1}), InspectionPhoto.validation_status == "validated",
                    InspectionPhoto.association_status.in_(("certain", "corrected")))
    return db.scalars(q).all()


def _video_count(inspection: Inspection) -> int:
    count = 0
    for sortie in (inspection.source_metadata or {}).get("sorties", []):
        if _video_state(sortie.get("run_id")).get("state") == "available":
            count += 1
    return count


def _video_state(run_id: str | None) -> dict:
    from ..simulator import _run_video_state
    if not run_id:
        return {"state": "not_recorded", "reason": "aucune sortie associée"}
    run = settings.simulator_runs_path / run_id
    if not run.is_dir():
        return {"state": "not_recorded", "reason": "dossier de la sortie absent du stockage du simulateur"}
    return _run_video_state(run)


def _report_status(db: Session, inspection: Inspection, state: str, user: User) -> dict:
    query = select(Report).where(Report.inspection_id == inspection.id)
    if user.role == "client":
        query = scoped_query("reports", user).where(Report.inspection_id == inspection.id)
    else:
        query = query.where(Report.status == "published") if user.role != "admin" else query
    latest = db.scalar(query.order_by(Report.version.desc()))
    if latest is None:
        return {"state": "none", "version": None}
    outdated = user.role == "admin" and _report_outdated(db, inspection, latest)
    status = "outdated" if outdated else latest.status
    return {"state": status, "label": REPORT_LABELS[status], "version": latest.version, "id": latest.id,
            "generated_at": common.iso(latest.generated_at or latest.published_at),
            "published_at": common.iso(latest.published_at) if latest.status == "published" else None,
            "published": latest.status == "published",
            "last_published_version": db.scalar(select(func.max(Report.version)).where(
                Report.inspection_id == inspection.id, Report.status == "published"))}


def _report_outdated(db: Session, inspection: Inspection, report: Report) -> bool:
    signature = (report.snapshot or {}).get("validation_signature")
    return signature is not None and signature != _signature(db, inspection)


def _signature(db: Session, inspection: Inspection) -> str:
    rows = db.execute(select(InspectionPhoto.id, InspectionPhoto.final_status, InspectionPhoto.final_types,
                             InspectionPhoto.apartment_id, InspectionPhoto.validation_status)
                      .where(InspectionPhoto.inspection_id == inspection.id).order_by(InspectionPhoto.id)).all()
    return hashlib.sha256(json.dumps([list(r) for r in rows], default=str).encode()).hexdigest()[:16]


def _counts(photos) -> dict:
    total = len(photos)
    validated = sum(1 for p in photos if p.validation_status == "validated")
    status = Counter(p.effective_status for p in photos)
    by_type = Counter(t for p in photos if p.effective_status == "defect" for t in p.effective_types)
    confirmed = [p for p in photos if p.validation_status == "validated" and p.final_status == "defect"]
    confirmed_types = Counter(t for p in confirmed for t in (p.final_types or []))
    return {"total": total, "validated": validated, "defect": status.get("defect", 0),
            "no_defect": status.get("no_defect", 0), "to_review": status.get("to_review", 0),
            "confirmed_defects": len(confirmed),
            "validated_no_defect": sum(1 for p in photos if p.validation_status == "validated" and p.final_status == "no_defect"),
            "by_type": {t: by_type.get(t, 0) for t in DEFECT_TYPES},
            "confirmed_by_type": {t: confirmed_types.get(t, 0) for t in DEFECT_TYPES}}


def _summary(db: Session, inspection: Inspection, photos, user: User) -> dict:
    counts = _counts(photos)
    meta = inspection.source_metadata or {}
    state = common.validation_state(counts["total"], counts["validated"], False)
    building_ids = set(meta.get("planned_buildings") or []) | {p.building_id for p in photos} | {inspection.building_id}
    if user.role == "client":
        building_ids = {p.building_id for p in photos} | {a.building_id for a in inspection.apartments
                                                          if a.id in common.owned_apartment_ids(db, user)}
    apartments = inspection.apartments
    if user.role == "client":
        owned = common.owned_apartment_ids(db, user)
        apartments = [a for a in apartments if a.id in owned]
    report = _report_status(db, inspection, state, user)
    if state == "validated":
        # All photographs are validated; the inspection itself is « Validée » only
        # once an administrator confirmed it and its report matches the decisions.
        state = "validated" if report["state"] in ("generated", "published") else "ready"
    if report["state"] == "published" and state in ("validated", "no_photos"):
        state = "published"
    sorties = meta.get("sorties") or []
    return {
        "id": inspection.id, "reference": inspection.reference, "title": inspection.title,
        "date": (inspection.completed_date or inspection.scheduled_date).isoformat() if (inspection.completed_date or inspection.scheduled_date) else None,
        "created_at": common.iso(inspection.created_at), "source": inspection.source,
        "drone": inspection.source == MISSION_SOURCE, "status": inspection.status,
        "buildings": common.building_codes(db, building_ids), "apartments": common.apartment_rows(apartments),
        "photo_count": counts["total"], "video_count": _video_count(inspection) if user.role == "admin" else 0,
        "sortie_count": len(sorties), "findings_count": counts["defect"],
        "validated_anomalies": counts["confirmed_defects"], "validated_count": counts["validated"],
        "validation_state": state, "validation_label": STATE_LABELS[state], "report": report,
        "coverage": {"complete": meta.get("complete"), "planned_points": meta.get("planned_points"),
                     "photographed_points": meta.get("photographed_points"),
                     "planned_buildings": len(meta.get("planned_buildings") or []),
                     "photographed_buildings": len(meta.get("photographed_buildings") or []),
                     "mission_status": meta.get("mission_status"), "scope": meta.get("scope")},
        "published": inspection.published,
        **_validation_info(db, inspection, state),
    }


def _validation_info(db: Session, inspection: Inspection, state: str) -> dict:
    if state not in ("validated", "published") or not inspection.reviewed_at:
        return {"validated_at": None, "validated_by": None}
    reviewer = db.get(User, inspection.reviewed_by_id) if inspection.reviewed_by_id else None
    return {"validated_at": common.iso(inspection.reviewed_at), "validated_by": reviewer.name if reviewer else None}


class _Filters(BaseModel):
    building: int | None = None
    apartment: int | None = None
    facade: str | None = None
    floor: int | None = None
    inspection: int | None = None
    status: str | None = None
    defect: str | None = None


def _photo_attrs(photo: InspectionPhoto) -> dict:
    certain = photo.association_status in ("certain", "corrected") and photo.apartment_id
    floor = photo.apartment.floor if certain and photo.apartment else (int(photo.floor_code[1:]) if photo.floor_code else None)
    return {"building": photo.building_id, "apartment": photo.apartment_id if certain else None,
            "facade": f"{photo.building_id}|{photo.facade_code}" if photo.facade_code else None,
            "floor": floor, "defect": set(photo.effective_types) if photo.effective_status == "defect" else set()}


PHOTO_DIMS = ("building", "apartment", "facade", "floor", "defect")


def _scope_attrs(inspection: Inspection, summary: dict) -> list[dict]:
    """Filter attributes of an inspection with no visible photograph (manual
    inspection, or a client who sees no validated photo yet): its concerned
    apartments (already restricted to the viewer), else its building."""
    rows = [{"building": a["building_id"], "apartment": a["id"], "facade": None, "floor": a.get("floor"), "defect": set()}
            for a in summary["apartments"]]
    return rows or [{"building": inspection.building_id, "apartment": None, "facade": None, "floor": None, "defect": set()}]


def _photo_match(attrs: dict, filters: _Filters, skip: str | None = None) -> bool:
    for dim in PHOTO_DIMS:
        if dim == skip:
            continue
        wanted = getattr(filters, dim)
        if wanted in (None, ""):
            continue
        if dim == "defect":
            if wanted not in attrs["defect"]:
                return False
        elif attrs[dim] != wanted:
            return False
    return True


@router.get("/inspections")
def list_inspections(building: int | None = None, apartment: int | None = None,
                     facade: str | None = Query(None, max_length=20), floor: int | None = None,
                     inspection: int | None = None, status: str | None = Query(None, max_length=20),
                     defect: str | None = Query(None, max_length=20), q: str | None = Query(None, max_length=80),
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    filters = _Filters(building=building, apartment=apartment, facade=facade, floor=floor, inspection=inspection,
                       status=status, defect=defect)
    inspections = db.scalars(_business_query(db, user)).all()
    if q:
        needle = q.lower()
        inspections = [i for i in inspections if needle in (i.title or "").lower() or needle in (i.reference or "").lower()]
    photos_by_insp: dict[int, list] = {}
    for photo in _photo_rows(db, [i.id for i in inspections], user):
        photos_by_insp.setdefault(photo.inspection_id, []).append(photo)
    summaries = {i.id: _summary(db, i, photos_by_insp.get(i.id, []), user) for i in inspections}
    attrs = {i.id: [_photo_attrs(p) for p in photos_by_insp.get(i.id, [])] or _scope_attrs(i, summaries[i.id])
             for i in inspections}
    photo_filter_active = any(getattr(filters, d) not in (None, "") for d in PHOTO_DIMS)

    def inspection_ok(insp: Inspection, skip: str | None = None) -> bool:
        if skip != "inspection" and filters.inspection and insp.id != filters.inspection:
            return False
        if skip != "status" and filters.status and summaries[insp.id]["validation_state"] != filters.status:
            return False
        return True

    def has_photo(insp: Inspection, skip: str | None = None) -> bool:
        active = any(getattr(filters, d) not in (None, "") for d in PHOTO_DIMS if d != skip)
        if not active:
            return True
        if not attrs[insp.id] and filters.building and skip != "building":
            return insp.building_id == filters.building and all(
                getattr(filters, d) in (None, "") for d in PHOTO_DIMS if d not in ("building", skip))
        return any(_photo_match(a, filters, skip) for a in attrs[insp.id])

    # Facets: values present in the accessible results when every OTHER filter applies.
    building_names = {}
    apartment_names = {}
    facets: dict[str, dict] = {d: {} for d in ("building", "apartment", "facade", "floor", "defect", "inspection", "status")}
    for insp in inspections:
        for b in summaries[insp.id]["buildings"]:
            building_names[b["id"]] = b["code"] or b["name"]
        for a in summaries[insp.id]["apartments"]:
            apartment_names[a["id"]] = f"{a['building_code']} · {a['code']}"
    for insp in inspections:
        for dim in PHOTO_DIMS:
            if not inspection_ok(insp):
                continue
            for a in attrs[insp.id]:
                if not _photo_match(a, filters, skip=dim):
                    continue
                values = a["defect"] if dim == "defect" else ([a[dim]] if a[dim] is not None else [])
                for value in values:
                    facets[dim][value] = facets[dim].get(value, 0) + 1
            if dim == "building" and not attrs[insp.id] and has_photo(insp, "building"):
                facets["building"].setdefault(insp.building_id, 0)
        if has_photo(insp) and inspection_ok(insp, "inspection"):
            facets["inspection"][insp.id] = 1
        if has_photo(insp) and inspection_ok(insp, "status"):
            state = summaries[insp.id]["validation_state"]
            facets["status"][state] = facets["status"].get(state, 0) + 1
    from ..models import Building
    # Labels: a building code is repeated across residences (A of Saada and A
    # of another residence), so ambiguous codes carry the residence name.
    building_rows = {b.id: b for b in db.scalars(select(Building).where(
        Building.id.in_(set(facets["building"]) | {a.building_id for a in db.scalars(
            select(Apartment).where(Apartment.id.in_(set(facets["apartment"]) or {-1})))} or {-1})))}
    code_count = Counter(b.code for b in building_rows.values())

    def building_label(bid) -> str:
        b = building_rows.get(bid)
        if not b:
            return str(building_names.get(bid, bid))
        residence = b.residence.name if b.residence else ""
        return f"{b.code or b.name} · {residence}" if code_count[b.code] > 1 and residence else (b.code or b.name)

    for bid in facets["building"]:
        building_names[bid] = building_label(bid)
    for aid in facets["apartment"]:
        a = db.get(Apartment, aid)
        apartment_names[aid] = f"{building_label(a.building_id)} · {naming.apartment_token(a)}" if a else str(aid)

    def options(dim):
        rows = facets[dim]
        if dim == "building":
            return sorted([{"value": k, "label": f"Bâtiment {building_names.get(k, k)}", "count": v} for k, v in rows.items()],
                          key=lambda o: (len(str(o["label"])), o["label"]))
        if dim == "apartment":
            return sorted([{"value": k, "label": apartment_names.get(k, str(k)), "count": v} for k, v in rows.items()],
                          key=lambda o: o["label"])
        if dim == "facade":
            out = []
            for k, v in rows.items():
                bid, code = k.split("|")
                out.append({"value": k, "label": f"{building_names.get(int(bid), bid)} · Façade {int(code[1:])}", "count": v})
            return sorted(out, key=lambda o: o["label"])
        if dim == "floor":
            return [{"value": k, "label": common.floor_label(k).capitalize(), "count": v} for k, v in sorted(rows.items())]
        if dim == "defect":
            return [{"value": k, "label": TYPE_LABELS[k], "count": v} for k, v in sorted(rows.items())]
        if dim == "status":
            order = list(STATE_LABELS)
            return [{"value": k, "label": STATE_LABELS[k], "count": v} for k, v in sorted(rows.items(), key=lambda kv: order.index(kv[0]))]
        return [{"value": i.id, "label": summaries[i.id]["title"] + f" ({summaries[i.id]['date'] or ''})", "count": 1}
                for i in sorted(inspections, key=lambda i: summaries[i.id]["date"] or "", reverse=True) if i.id in rows]

    items = []
    for insp in inspections:
        if not inspection_ok(insp) or not has_photo(insp):
            continue
        item = dict(summaries[insp.id])
        if photo_filter_active:
            item["matching_photos"] = (sum(1 for a in attrs[insp.id] if _photo_match(a, filters))
                                       if photos_by_insp.get(insp.id) else 0)
        items.append(item)
    items.sort(key=lambda i: (i["date"] or "", i["created_at"] or "", i["id"]), reverse=True)
    return {"items": items, "total": len(items), "facets": {d: options(d) for d in facets}}


# --------------------------------------------------------------------------- detail
def _sorties(inspection: Inspection, user: User) -> list[dict]:
    out = []
    for sortie in (inspection.source_metadata or {}).get("sorties", []):
        state = _video_state(sortie.get("run_id")) if user.role == "admin" else {"state": "restricted"}
        out.append({"index": sortie["index"], "run_id": sortie.get("run_id") if user.role == "admin" else None,
                    "video_state": state.get("state"), "video_reason": state.get("reason", ""),
                    "duration_s": state.get("duration_s")})
    return out


@router.get("/inspections/{inspection_id}")
def inspection_detail(inspection_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inspection = common.inspection_for(db, inspection_id, user)
    photos = db.scalars(common.visible_photos_query(db, inspection, user)).all()
    data = _summary(db, inspection, photos, user)
    data["counts"] = _counts(photos)
    data["photos"] = [common.photo_data(p, user) for p in photos]
    data["sorties"] = _sorties(inspection, user)
    data["redirected_from"] = inspection_id if inspection.id != inspection_id else None
    reports_q = select(Report).where(Report.inspection_id == inspection.id)
    if user.role == "client":
        reports_q = scoped_query("reports", user).where(Report.inspection_id == inspection.id)
    if user.role != "admin":
        reports_q = reports_q.where(Report.status == "published")
    data["reports"] = [{"id": r.id, "version": r.version, "status": r.status,
                        "generated_at": common.iso(r.generated_at or r.published_at),
                        "published_at": common.iso(r.published_at) if r.status == "published" else None,
                        "format": (r.snapshot or {}).get("format", "legacy")}
                       for r in db.scalars(reports_q.order_by(Report.version.desc()))]
    if user.role == "admin":
        from .interventions import intervention_summary
        data["interventions"] = [intervention_summary(db, i, user) for i in db.scalars(
            select(Intervention).where(Intervention.inspection_id == inspection.id).order_by(Intervention.id.desc()))]
        residence = inspection.building.residence if inspection.building else None
        data["residence"] = residence.name if residence else ""
        data["apartment_choices"] = common.apartment_rows(list(db.scalars(select(Apartment).where(
            Apartment.building_id.in_({p.building_id for p in photos} or {inspection.building_id})))))
    else:
        data["interventions"] = []
    return data


# --------------------------------------------------------------------------- images & videos
def _thumbnail(path: Path, storage_key: str) -> Path:
    from PIL import Image
    cache = settings.storage_path / "thumbs"
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{Path(storage_key).stem}_480.jpg"
    if not target.is_file():
        with Image.open(path) as image:
            image.thumbnail((480, 480))
            image.convert("RGB").save(target, "JPEG", quality=82)
    return target


@router.get("/photos/{photo_id}/image")
def photo_image(photo_id: int, size: str = Query("full", pattern="^(thumb|full)$"), download: bool = False,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    photo = common.photo_for(db, photo_id, user)
    path = settings.storage_path / photo.attachment.storage_key
    if not path.is_file():
        raise HTTPException(404, "Fichier de la photographie indisponible.")
    if size == "thumb":
        try:
            path = _thumbnail(path, photo.attachment.storage_key)
        except OSError:
            pass
    return FileResponse(path, media_type="image/jpeg", filename=photo.business_name,
                        content_disposition_type="attachment" if download else "inline",
                        headers={"Cache-Control": "private, max-age=600"})


@router.get("/inspections/{inspection_id}/sorties/{index}/video")
def sortie_video(inspection_id: int, index: int, download: bool = False, actor: User = Depends(administrator),
                 db: Session = Depends(get_db)):
    inspection = common.resolve_business(db, inspection_id)
    sortie = next((s for s in (inspection.source_metadata or {}).get("sorties", []) if s.get("index") == index), None)
    if not sortie:
        raise HTTPException(404, "Sortie introuvable pour cette inspection.")
    run = (settings.simulator_runs_path / sortie["run_id"]).resolve()
    try:
        run.relative_to(settings.simulator_runs_path.resolve())
    except ValueError:
        raise HTTPException(422, "Sortie hors racine autorisée.")
    state = _video_state(sortie["run_id"])
    if state.get("state") != "available":
        raise HTTPException(409, f"Vidéo indisponible : {state.get('reason') or state.get('state')}")
    video = (run / "analysis" / str(state.get("path", "flight_video.mp4"))).resolve()
    try:
        video.relative_to(run / "analysis")
    except ValueError:
        raise HTTPException(422, "Chemin vidéo invalide.")
    name = f"{inspection.reference}_sortie_{index}.mp4"
    return FileResponse(video, media_type="video/mp4", filename=name,
                        content_disposition_type="attachment" if download else "inline",
                        headers={"Cache-Control": "private, no-store"})


# --------------------------------------------------------------------------- validation
class Decision(BaseModel):
    # reset: back to « Non validée », the reference proposal is shown again.
    decision: str = Field(pattern="^(defect|no_defect|to_review|reset)$")
    types: list[str] = Field(default_factory=list, max_length=5)
    note: str = Field(default="", max_length=1000)


class BulkDecision(Decision):
    photo_ids: list[int] = Field(min_length=1, max_length=5000)
    # Gallery the selection was made in. Every photograph must still belong to it,
    # so that a stale page never validates a photograph the administrator did not see.
    gallery: str | None = Field(default=None, pattern="^(defect|no_defect|to_review)$")
    # Confirm each presumed anomaly with ITS OWN proposed types.
    keep_types: bool = False


def _snapshot(photo: InspectionPhoto) -> dict:
    return {"final_status": photo.final_status, "final_types": list(photo.final_types or []),
            "validation_status": photo.validation_status, "apartment_id": photo.apartment_id,
            "business_name": photo.business_name, "association_status": photo.association_status,
            "validated_by_id": photo.validated_by_id, "validated_at": common.iso(photo.validated_at)}


def _apply(db: Session, photo: InspectionPhoto, body: Decision, actor: User, types: list[str] | None = None) -> bool:
    """Record one decision. Returns False when it would change nothing (no event)."""
    types = sorted(set(body.types if types is None else types))
    if any(t not in DEFECT_TYPES for t in types):
        raise HTTPException(422, "Type d’anomalie inconnu.")
    if body.decision == "defect" and not types:
        raise HTTPException(422, f"Choisissez au moins un type d’anomalie ({photo.business_name}).")
    before = _snapshot(photo)
    validated = body.decision in ("defect", "no_defect")
    new_status = None if body.decision == "reset" else body.decision
    new_types = types if body.decision == "defect" else []
    unchanged = (before["final_status"] == new_status and sorted(before["final_types"]) == new_types
                 and before["validation_status"] == ("validated" if validated else "not_validated")
                 and (not body.note or body.note == photo.note))
    if unchanged:
        return False
    photo.final_status = new_status
    photo.final_types = new_types
    if validated:
        photo.validation_status, photo.validated_by_id, photo.validated_at = "validated", actor.id, now()
    else:
        photo.validation_status, photo.validated_by_id, photo.validated_at = "not_validated", None, None
    if body.note:
        photo.note = body.note
    action = {"defect": "anomaly_confirmed" if photo.proposed_status == "defect" else "anomaly_declared",
              "no_defect": "anomaly_rejected" if before["final_status"] == "defect" or photo.proposed_status == "defect" else "no_defect_confirmed",
              "to_review": "left_to_review", "reset": "reset_to_unvalidated"}[body.decision]
    db.add(PhotoClassificationEvent(photo_id=photo.id, actor_id=actor.id, action=action, previous=before,
                                    new=_snapshot(photo), note=body.note))
    return True


@router.post("/photos/{photo_id}/decision")
def decide(photo_id: int, body: Decision, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    photo = db.get(InspectionPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Photographie introuvable.")
    _apply(db, photo, body, actor)
    audit(db, actor, "Photo classée", "inspections", photo.inspection_id, f"{photo.business_name}: {body.decision} {body.types}")
    db.commit()
    db.refresh(photo)
    photos = db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == photo.inspection_id)).all()
    return {"photo": common.photo_data(photo, actor), "counts": _counts(photos)}


@router.post("/inspections/{inspection_id}/photos/bulk")
def bulk_decide(inspection_id: int, body: BulkDecision, actor: User = Depends(administrator),
                db: Session = Depends(get_db)):
    inspection = common.resolve_business(db, inspection_id)
    photos = db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == inspection.id,
                                                      InspectionPhoto.id.in_(body.photo_ids))).all()
    if len(photos) != len(set(body.photo_ids)):
        raise HTTPException(422, "Certaines photographies n’appartiennent pas à cette inspection.")
    if body.gallery:
        moved = [p.business_name for p in photos if p.effective_status != body.gallery]
        if moved:
            raise HTTPException(409, f"{len(moved)} photographie(s) ont changé de galerie depuis l’affichage "
                                     f"(ex. {moved[0]}). Actualisez la page avant de valider.")
    if body.keep_types and body.decision != "defect":
        raise HTTPException(422, "Les types proposés ne s’appliquent qu’à une confirmation d’anomalie.")
    if body.decision == "no_defect" and body.gallery is None:
        unknown = [p.business_name for p in photos if p.effective_status == "to_review"]
        if unknown:
            # A photograph to examine is never made « normal » implicitly.
            raise HTTPException(422, "Une photographie à examiner exige une classification explicite "
                                     "(indiquez la galerie « to_review »).")
    if body.keep_types:
        missing = [p.business_name for p in photos if not p.effective_types]
        if missing:
            raise HTTPException(422, f"{len(missing)} photographie(s) n’ont aucun type proposé (ex. {missing[0]}) : "
                                     "choisissez le type explicitement.")
    changed = [p for p in photos if _apply(db, p, body, actor, list(p.effective_types) if body.keep_types else None)]
    audit(db, actor, "Validation groupée", "inspections", inspection.id,
          f"{len(changed)}/{len(photos)} photos: {body.decision} {'types proposés' if body.keep_types else body.types}")
    db.commit()
    all_photos = db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == inspection.id)).all()
    return {"updated": len(changed), "unchanged": len(photos) - len(changed), "counts": _counts(all_photos),
            "photos": [common.photo_data(p, actor) for p in photos]}


class Association(BaseModel):
    apartment_id: int | None = None
    note: str = Field(default="", max_length=1000)


@router.post("/photos/{photo_id}/association")
def associate(photo_id: int, body: Association, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    photo = db.get(InspectionPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Photographie introuvable.")
    apartment = None
    if body.apartment_id is not None:
        apartment = db.get(Apartment, body.apartment_id)
        if apartment is None or apartment.building_id != photo.building_id:
            raise HTTPException(422, "L’appartement doit appartenir au bâtiment photographié.")
    before = _snapshot(photo)
    if apartment is not None and photo.apartment_id == apartment.id and photo.association_status in ("certain", "corrected"):
        return {"photo": common.photo_data(photo, actor)}
    photo.apartment_id = apartment.id if apartment else None
    photo.apartment = apartment
    photo.association_status = "corrected" if apartment else "uncertain"
    assign_name(db, photo)
    db.add(PhotoClassificationEvent(photo_id=photo.id, actor_id=actor.id, action="association_corrected",
                                    previous=before, new=_snapshot(photo), note=body.note))
    inspection = db.get(Inspection, photo.inspection_id)
    db.flush()
    if inspection.mission_key:
        refresh_business_inspection(db, inspection)
    audit(db, actor, "Association photo corrigée", "inspections", inspection.id,
          f"{before['business_name']} → {photo.business_name}")
    db.commit()
    db.refresh(photo)
    return {"photo": common.photo_data(photo, actor)}


@router.get("/photos/{photo_id}/history")
def photo_history(photo_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    photo = db.get(InspectionPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Photographie introuvable.")
    events = db.scalars(select(PhotoClassificationEvent).where(PhotoClassificationEvent.photo_id == photo_id)
                        .order_by(PhotoClassificationEvent.id.desc())).all()
    return [{"id": e.id, "action": e.action, "actor": e.actor.name if e.actor else None,
             "at": common.iso(e.created_at), "previous": e.previous, "new": e.new, "note": e.note} for e in events]


# --------------------------------------------------------------------------- reports
def _pdf_response(content: bytes, filename: str, download: bool) -> Response:
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'{"attachment" if download else "inline"}; filename="{filename}"',
        "Cache-Control": "private, no-store"})


@router.get("/inspections/{inspection_id}/report/preview")
def report_preview(inspection_id: int, download: bool = False, actor: User = Depends(administrator),
                   db: Session = Depends(get_db)):
    inspection = common.resolve_business(db, inspection_id)
    snapshot = pdf.freeze(db, inspection, actor)
    content = pdf.render(snapshot, version=None, viewer_apartments=None)
    return _pdf_response(content, f"{inspection.reference}_apercu.pdf", download)


def _all_photos(db: Session, inspection: Inspection) -> list[InspectionPhoto]:
    return db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == inspection.id)).all()


def _require_validated(photos: list[InspectionPhoto]) -> None:
    if not photos:
        raise HTTPException(409, "Aucune photographie : il n’y a rien à valider.")
    pending = sum(1 for p in photos if p.validation_status != "validated")
    if pending:
        raise HTTPException(409, f"{pending} photographie(s) restent non validées ou à examiner : "
                                 "l’inspection ne peut pas encore être validée.")


def _generate(db: Session, inspection: Inspection, actor: User) -> tuple[Report, bool]:
    """Validate the inspection and store its report; idempotent.

    Returns the report matching the current decisions, created only if no
    version matches them yet (double click, reload or concurrent request).
    """
    photos = _all_photos(db, inspection)
    _require_validated(photos)
    signature = _signature(db, inspection)
    latest = common.latest_report(db, inspection.id)
    if latest and (latest.snapshot or {}).get("validation_signature") == signature:
        return latest, False
    snapshot = pdf.freeze(db, inspection, actor)
    snapshot["validation_signature"] = signature
    try:
        # Render once now: a report that cannot be produced is never recorded.
        pdf.render(snapshot, version=(latest.version + 1) if latest else 1, viewer_apartments=None)
    except Exception as exc:  # noqa: BLE001 - surfaced to the administrator, validations are kept
        raise HTTPException(500, "La génération du rapport PDF a échoué ; les validations des photographies "
                                 "sont conservées. Réessayez.") from exc
    version = (db.scalar(select(func.max(Report.version)).where(Report.inspection_id == inspection.id)) or 0) + 1
    stamp = now()
    report = Report(inspection_id=inspection.id, generated_by=actor.id, version=version, snapshot=snapshot,
                    status="generated", generated_at=stamp, published_at=stamp)
    db.add(report)
    inspection.review_status = "validated"
    inspection.reviewed_at, inspection.reviewed_by_id = stamp, actor.id
    try:
        db.flush()
    except IntegrityError:
        # Another request created this version at the same time: use it.
        db.rollback()
        existing = common.latest_report(db, inspection.id)
        if existing and (existing.snapshot or {}).get("validation_signature") == signature:
            return existing, False
        raise HTTPException(409, "Un autre rapport vient d’être généré ; actualisez la page.") from None
    audit(db, actor, "Inspection validée", "inspections", inspection.id, f"Rapport V{version} généré")
    return report, True


def _report_row(db: Session, report: Report, latest_ids: dict[int, int]) -> dict:
    snap = report.snapshot or {}
    inspection = report.inspection
    v3 = snap.get("format") == "v3"
    latest = latest_ids.get(report.inspection_id) == report.id
    status = report.status
    if v3 and latest and _report_outdated(db, inspection, report):
        status = "outdated"
    elif not latest and status == "generated":
        status = "superseded"
    anomalies = len(snap.get("anomalies") or []) if v3 else None
    return {"id": report.id, "version": report.version, "status": status, "status_label": REPORT_LABELS[status],
            "published": report.status == "published", "format": snap.get("format", "legacy"),
            "title": f"Rapport d’inspection — {inspection.title}" if inspection else f"Rapport {report.id}",
            "inspection": {"id": inspection.id, "reference": inspection.reference, "title": inspection.title}
            if inspection else None,
            "buildings": snap.get("buildings") or [], "apartments": snap.get("apartments") or [],
            "generated_at": common.iso(report.generated_at or report.published_at),
            "published_at": common.iso(report.published_at) if report.status == "published" else None,
            "anomalies": anomalies, "latest": latest,
            "can_publish": report.status == "generated" and latest and status != "outdated"}


@router.post("/inspections/{inspection_id}/validate")
def validate_inspection(inspection_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    inspection = common.resolve_business(db, inspection_id)
    report, created = _generate(db, inspection, actor)
    db.commit()
    latest_ids = {report.inspection_id: report.id}
    return {"created": created, "report": _report_row(db, report, latest_ids)}


def _publish(db: Session, report: Report, actor: User) -> int:
    inspection = report.inspection
    photos = _all_photos(db, inspection)
    from ..models import ClientApartment, Purchase, ReportApartmentRecipient, ReportRecipient
    apartment_ids = sorted({p.apartment_id for p in photos if p.apartment_id and p.association_status in ("certain", "corrected")})
    recipients = owners(db, apartment_ids)
    # Owners through a current purchase and clients associated by the administrator.
    for purchase in db.scalars(select(Purchase).where(Purchase.apartment_id.in_(apartment_ids or [-1]), Purchase.ended_at.is_(None))):
        db.add(ReportRecipient(report_id=report.id, purchase_id=purchase.id, apartment_id=purchase.apartment_id,
                               client_id=purchase.client_id))
    for link in db.scalars(select(ClientApartment).where(ClientApartment.apartment_id.in_(apartment_ids or [-1]))):
        db.add(ReportApartmentRecipient(report_id=report.id, apartment_id=link.apartment_id, client_id=link.client_id))
    first = not db.scalar(select(func.count()).select_from(Report).where(
        Report.inspection_id == inspection.id, Report.status == "published"))
    report.status, report.published_at, report.published_by_id = "published", now(), actor.id
    inspection.published = True
    inspection.review_status = "approved"
    link = f"/app/inspections/{inspection.id}"
    for client_id in sorted({r.client_id for r in recipients}):
        common.notify(db, client_id, "Nouveau rapport disponible",
                      f"{inspection.title} — rapport V{report.version} publié pour vos biens.", "report_available", link,
                      "inspections", inspection.id)
        if first:
            common.notify(db, client_id, "Nouvelle inspection publiée", inspection.title, "inspection_published",
                          link, "inspections", inspection.id)
    audit(db, actor, "Rapport publié", "inspections", inspection.id, f"V{report.version}; destinataires={len(recipients)}")
    return len({r.client_id for r in recipients})


@router.post("/inspections/{inspection_id}/report/publish", status_code=201)
def report_publish(inspection_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    """Validate if needed, then publish the report matching the current decisions."""
    inspection = common.resolve_business(db, inspection_id)
    report, _created = _generate(db, inspection, actor)
    if report.status == "published":
        raise HTTPException(409, f"La version V{report.version} correspond déjà aux validations actuelles.")
    count = _publish(db, report, actor)
    db.commit()
    return {"id": report.id, "version": report.version, "recipients": count}


@router.post("/reports/{report_id}/publish")
def publish_report(report_id: int, actor: User = Depends(administrator), db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None or (report.snapshot or {}).get("format") != "v3":
        raise HTTPException(404, "Rapport introuvable.")
    if report.status == "published":
        raise HTTPException(409, f"La version V{report.version} est déjà publiée.")
    latest = common.latest_report(db, report.inspection_id)
    if latest is None or latest.id != report.id:
        raise HTTPException(409, "Une version plus récente existe : publiez la dernière version.")
    if _report_outdated(db, report.inspection, report):
        raise HTTPException(409, "L’inspection a été modifiée depuis ce rapport : validez-la de nouveau pour "
                                 "générer une version à jour.")
    count = _publish(db, report, actor)
    db.commit()
    return {"id": report.id, "version": report.version, "recipients": count}


@router.get("/reports")
def list_reports(actor: User = Depends(administrator), db: Session = Depends(get_db)):
    reports = db.scalars(select(Report).order_by(Report.id.desc())).all()
    latest_ids: dict[int, int] = {}
    for r in sorted(reports, key=lambda r: r.version):
        latest_ids[r.inspection_id] = r.id
    return [_report_row(db, r, latest_ids) for r in reports]


@router.get("/reports/{report_id}/pdf")
def report_pdf(report_id: int, download: bool = True, user: User = Depends(current_user), db: Session = Depends(get_db)):
    report = db.scalar(scoped_query("reports", user).where(Report.id == report_id)) if user.role != "technician" else None
    if report is not None and user.role == "client" and report.status != "published":
        report = None
    if report is None:
        raise HTTPException(404, "Rapport introuvable ou non accessible.")
    if (report.snapshot or {}).get("format") != "v3":
        from ..reports import build_pdf
        content = build_pdf(db, report, user)
    else:
        allowed = None
        if user.role == "client":
            allowed = _client_allowed(db, report, user)
        content = pdf.render(report.snapshot, version=report.version, viewer_apartments=allowed)
    inspection = db.get(Inspection, report.inspection_id)
    return _pdf_response(content, f"{inspection.reference}_V{report.version}.pdf", download)


def _client_allowed(db: Session, report: Report, user: User) -> set[int]:
    from ..models import ReportApartmentRecipient
    from ..models import ReportRecipient
    rows = set(db.scalars(select(ReportApartmentRecipient.apartment_id).where(
        ReportApartmentRecipient.report_id == report.id, ReportApartmentRecipient.client_id == user.id)).all())
    rows |= set(db.scalars(select(ReportRecipient.apartment_id).where(
        ReportRecipient.report_id == report.id, ReportRecipient.client_id == user.id)).all())
    current = common.owned_apartment_ids(db, user)
    return {a for a in rows if a in current}
