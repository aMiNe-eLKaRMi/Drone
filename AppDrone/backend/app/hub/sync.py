"""Business inspections: one per drone mission, with its photos.

Idempotent and additive. Former per-sortie / per-building simulator
inspections stay in the database and point to their business inspection
(``merged_into_id``); their attachments (the photos) are not moved: an
``inspection_photos`` row gives each one its business name, location and
classifications.

* Grouping: every sortie (run) of the same application mission → one
  inspection (a battery stop then resume stays one inspection). Two missions
  → two inspections. Old runs without a mission id are their own mission.
* Proposed classification: the pre-annotated reference
  (``ReferenceDefectProvider``), read only; the permanent file is never
  written. Every new photo starts « non validée ».
* Human reviews already recorded on reference findings are carried over.
"""
from __future__ import annotations

import json
import re
import logging
from datetime import date
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    AiAnalysisResult,
    AiFinding,
    Apartment,
    Attachment,
    Building,
    Inspection,
    InspectionPhoto,
    Residence,
    SimulatorMission,
    User,
    now,
)
from . import naming

logger = logging.getLogger(__name__)
DEFECT_TYPES = ("crack", "leakage", "abscission", "corrosion", "bulge")
MISSION_SOURCE = "drone_mission"


def _key_for(child: Inspection) -> str | None:
    meta = child.source_metadata or {}
    if meta.get("mission_id"):
        return f"mission:{meta['mission_id']}"
    if meta.get("run_id"):
        return f"run:{meta['run_id']}"
    return None


def _admin_id(db: Session) -> int:
    return db.scalar(select(User.id).where(User.role == "admin").order_by(User.id)) or 1


def _reference_provider():
    try:
        from ..ai.service import ReferenceDefectProvider
        return ReferenceDefectProvider(settings.reference_defects_path,
                                       max_position_m=settings.reference_max_position_m,
                                       max_angle_deg=settings.reference_max_angle_deg,
                                       min_similarity=settings.reference_min_similarity)
    except Exception:  # pragma: no cover - configuration problem, photos stay « à examiner »
        logger.exception("reference_provider_unavailable")
        return None


def _sidecar(run_id: str, filename: str) -> dict | None:
    if not run_id or not filename:
        return None
    path = settings.simulator_runs_path / run_id / "inspection_frames" / Path(filename).with_suffix(".json").name
    try:
        path.resolve().relative_to(settings.simulator_runs_path.resolve())
        meta = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def _proposal_from_result(result: AiAnalysisResult) -> tuple[str, list, dict]:
    types = sorted({f.class_name for f in result.findings if f.origin == "model"})
    if result.status == "defects_found" and types:
        status = "defect"
    elif result.status == "no_defect":
        status = "no_defect"
    else:
        status = "to_review"
    return status, types if status == "defect" else [], {"reason": (result.summary_fr or "")[:300],
                                                          "result_id": result.id, "provider": result.provider}


def _reference_identity(provider) -> dict:
    """Reference points by (run, file name): the campaign photos that ARE the reference images."""
    if provider is None:
        return {}
    try:
        loaded = provider._load(silent=True)
    except Exception:
        return {}
    if not loaded:
        return {}
    return {(p.source_run_id, p.source_image_name): p for p in loaded[0].points.values()}


def _propose(db: Session, provider, photo: InspectionPhoto, mission_id: str | None, filename: str,
             cache: dict, identity: dict | None = None) -> None:
    """Proposed classification of one photo; never a validation."""
    point = (identity or {}).get((photo.run_id, filename))
    if point is not None and photo.image_sha256 and point.reference_sha256 == photo.image_sha256:
        if point.status == "defect_detected":
            photo.proposed_status, photo.proposed_types = "defect", sorted(set(point.defect_types))
        elif point.status == "no_defect":
            photo.proposed_status, photo.proposed_types = "no_defect", []
        else:
            photo.proposed_status, photo.proposed_types = "to_review", []
        photo.proposed_source = "reference"
        photo.proposed_detail = {"reason": f"Photo identique à l’image de référence du point {point.point_id} "
                                           "(empreinte SHA-256 vérifiée).", "point_id": point.point_id,
                                 "match_status": "identical"}
        return
    result = None
    if mission_id and photo.run_id:
        key = f"run/{mission_id}/{photo.run_id}/{filename}"
        result = cache.get(key)
    if result is not None and result.provider == "reference":
        status, types, detail = _proposal_from_result(result)
        photo.proposed_status, photo.proposed_types, photo.proposed_detail = status, types, detail
        photo.proposed_source = "reference"
        reviewed = [f for f in result.findings if f.review_status in ("confirmed", "rejected") and f.reviewed_by_id]
        if reviewed:
            confirmed = sorted({f.class_name for f in reviewed if f.review_status == "confirmed"})
            last = max(reviewed, key=lambda f: f.reviewed_at or now())
            photo.final_status = "defect" if confirmed else "no_defect"
            photo.final_types = confirmed
            photo.validation_status = "validated"
            photo.validated_by_id = last.reviewed_by_id
            photo.validated_at = last.reviewed_at
            photo.note = "Décision reprise de la revue humaine déjà réalisée."
        return
    meta = _sidecar(photo.run_id, filename)
    if provider is None or meta is None:
        photo.proposed_status, photo.proposed_types = "to_review", []
        photo.proposed_source = "none"
        photo.proposed_detail = {"reason": "Métadonnées de capture indisponibles : aucune proposition de la référence."}
        return
    path = settings.storage_path / photo.attachment.storage_key
    try:
        data = path.read_bytes()
        answer, info = provider.analyze_photo(meta, data)
    except Exception as exc:  # unreadable file or reference unavailable: never « no defect »
        photo.proposed_status, photo.proposed_types = "to_review", []
        photo.proposed_source = "reference"
        photo.proposed_detail = {"reason": f"Référence indisponible ({type(exc).__name__})."}
        return
    types = sorted({d.class_name for d in answer.defects})
    if answer.status == "defects_found" and types:
        photo.proposed_status, photo.proposed_types = "defect", types
    elif answer.status == "no_defect":
        photo.proposed_status, photo.proposed_types = "no_defect", []
    else:
        photo.proposed_status, photo.proposed_types = "to_review", []
    photo.proposed_source = "reference"
    photo.proposed_detail = {"reason": info.get("reason_fr", ""), "point_id": info.get("point_id"),
                             "match_status": info.get("match_status")}


def _location(db: Session, attachment: Attachment, fallback_building: Building, inspection: Inspection,
              buildings_by_ref: dict, apartments_by_ref: dict):
    meta = attachment.source_metadata or {}
    building = buildings_by_ref.get(meta.get("building_ref")) or fallback_building
    apartment, status = None, "uncertain"
    if meta.get("apartment_association") == "exclusive" and meta.get("apartment_ref") in apartments_by_ref:
        candidate = apartments_by_ref[meta["apartment_ref"]]
        if candidate.building_id == building.id:
            apartment, status = candidate, "certain"
    elif not meta.get("run_id") and inspection.target_type == "apartment" and len(inspection.apartments) == 1:
        apartment, status = inspection.apartments[0], "certain"
    candidates = list(meta.get("apartment_candidates") or [])
    if meta.get("apartment_association") == "primary" and meta.get("apartment_ref"):
        candidates = [meta["apartment_ref"]] + [c for c in candidates if c != meta["apartment_ref"]]
    return building, apartment, status, candidates, meta.get("facade_ref"), meta.get("floor_ref")


def assign_name(db: Session, photo: InspectionPhoto, used: dict | None = None) -> str:
    """Next free business name in this inspection for the photo's location."""
    building = photo.building or db.get(Building, photo.building_id)
    apartment = photo.apartment or (db.get(Apartment, photo.apartment_id) if photo.apartment_id else None)
    prefix = naming.name_prefix(building, apartment, photo.facade_code, photo.floor_code)
    if used is None:
        used = {}
    if prefix not in used:
        names = db.scalars(select(InspectionPhoto.business_name).where(
            InspectionPhoto.inspection_id == photo.inspection_id,
            InspectionPhoto.business_name.like(prefix + "_I%"))).all()
        used[prefix] = max([s for s in (naming.sequence_of(n, prefix) for n in names) if s] or [0])
    used[prefix] += 1
    photo.business_name = naming.photo_name(prefix, used[prefix])
    return photo.business_name


def _ensure_business_inspection(db: Session, key: str, children: list[Inspection], admin_id: int) -> Inspection:
    parent = db.scalar(select(Inspection).where(Inspection.mission_key == key))
    if parent is None:
        first = min(children, key=lambda c: c.id)
        short = key.split(":", 1)[1]
        reference = f"INS-{short[:8].upper()}" if key.startswith("mission:") else f"INS-R{short[-13:]}"
        parent = Inspection(reference=reference, title="Inspection par drone", building_id=first.building_id,
                            target_type="building", responsible_id=first.responsible_id or admin_id,
                            scheduled_date=first.scheduled_date or date.today(), status="completed",
                            observations="", conclusion="", review_status="draft", source=MISSION_SOURCE,
                            external_reference=None, mission_key=key, source_metadata={},
                            created_at=min(c.created_at for c in children))
        db.add(parent)
        db.flush()
    for child in children:
        if child.merged_into_id != parent.id:
            child.merged_into_id = parent.id
    return parent


def _point_key(meta: dict) -> str | None:
    """Identity of the planned point a photo covers: the coverage key, else the
    point index of the capture request inside its sortie (``initial_0042_1`` →
    42, the trailing number being the attempt). Each sortie numbers its own
    plan from 0 (a resumed sortie flies the remaining points only), so the
    index is qualified by the run."""
    if meta.get("coverage_key"):
        return json.dumps(meta["coverage_key"], sort_keys=True)
    request = str(meta.get("request_id") or "")
    match = re.match(r"^[a-z]+_(\d+)(?:_\d+)?$", request)
    return f"{meta.get('run_id') or ''}:{int(match.group(1))}" if match else None


def refresh_business_inspection(db: Session, parent: Inspection) -> None:
    """Title, perimeter, sorties and coverage from the real mission data."""
    children = list(db.scalars(select(Inspection).where(Inspection.merged_into_id == parent.id)))
    photos = list(db.scalars(select(InspectionPhoto).where(InspectionPhoto.inspection_id == parent.id)))
    key = parent.mission_key or ""
    mission = db.get(SimulatorMission, key.split(":", 1)[1]) if key.startswith("mission:") else None
    runs = sorted({(c.source_metadata or {}).get("run_id") for c in children if (c.source_metadata or {}).get("run_id")})
    scope = mission.scope if mission else "buildings"
    targets = list(mission.target_references or []) if mission else []
    child_buildings = {c.building_id for c in children}
    target_buildings = list(db.scalars(select(Building).where(Building.reference.in_(targets)))) if targets else []
    target_apartments = list(db.scalars(select(Apartment).where(Apartment.reference.in_(targets)))) if targets else []
    if scope == "apartments":
        buildings = list(db.scalars(select(Building).where(Building.id.in_({a.building_id for a in target_apartments} | child_buildings))))
    elif scope == "buildings" and target_buildings:
        buildings = target_buildings
    else:
        buildings = list(db.scalars(select(Building).where(Building.id.in_(child_buildings | {p.building_id for p in photos}))))
    residence = db.get(Residence, buildings[0].residence_id) if buildings else None
    total = len(db.scalars(select(Building.id).where(Building.residence_id == residence.id)).all()) if residence else None
    parent.title = naming.inspection_title(scope, buildings, target_apartments if scope == "apartments" else [],
                                           residence.name if residence else "Résidence", total)[:200]
    if buildings:
        parent.building_id = sorted(buildings, key=lambda b: b.code or "")[0].id
    parent.target_type = "apartment" if scope == "apartments" else "building"
    concerned = {a.id: a for a in target_apartments}
    for photo in photos:
        if photo.apartment_id and photo.association_status in ("certain", "corrected"):
            concerned.setdefault(photo.apartment_id, photo.apartment or db.get(Apartment, photo.apartment_id))
    parent.apartments = [a for a in concerned.values() if a is not None]
    photographed_buildings = sorted({p.building_id for p in photos})
    planned_points = int((mission.plan or {}).get("inspection_points") or 0) if mission else 0
    points = {k for k in (_point_key(p.attachment.source_metadata or {}) for p in photos) if k}
    statuses = [(c.source_metadata or {}).get("mission_status") for c in children]
    if mission:
        started = mission.started_at or mission.created_at
        parent.scheduled_date = (started or parent.created_at).date()
        finished = mission.finished_at
        mission_state = mission.status
    else:
        parent.scheduled_date = min((c.scheduled_date for c in children), default=parent.scheduled_date)
        finished = None
        mission_state = "finished" if any(c.status == "completed" for c in children) else "failed"
    if mission_state in ("finished", "failed", "stopped", "cancelled"):
        parent.status = "completed" if photos else "cancelled"
        parent.completed_date = (finished.date() if finished else max((c.completed_date or c.scheduled_date for c in children), default=None))
    else:
        parent.status = "in_progress"
    complete = bool(planned_points) and len(points) >= planned_points
    parent.source_metadata = {
        "mission_id": mission.id if mission else None, "scope": scope, "target_references": targets,
        "mission_status": mission_state, "sorties": [{"index": i + 1, "run_id": r} for i, r in enumerate(runs)],
        "flight_statuses": statuses, "planned_points": planned_points,
        "photographed_points": min(len(points), planned_points) if planned_points else len(points),
        "planned_buildings": [b.id for b in buildings], "photographed_buildings": photographed_buildings,
        "complete": complete, "child_inspection_ids": sorted(c.id for c in children),
    }


def sync_photos(db: Session, inspection: Inspection, sources: list[Inspection], provider, cache: dict,
                sortie_of: dict, identity: dict | None = None) -> int:
    known = set(db.scalars(select(InspectionPhoto.attachment_id).where(
        InspectionPhoto.inspection_id == inspection.id)).all())
    source_ids = [s.id for s in sources]
    attachments = list(db.scalars(select(Attachment).where(
        Attachment.inspection_id.in_(source_ids), Attachment.content_type.like("image/%")).order_by(Attachment.id)))
    attachments = [a for a in attachments if a.id not in known]
    if not attachments:
        return 0
    refs = {(a.source_metadata or {}).get("building_ref") for a in attachments}
    buildings_by_ref = {b.reference: b for b in db.scalars(select(Building).where(Building.reference.in_(refs)))}
    apt_refs = {(a.source_metadata or {}).get("apartment_ref") for a in attachments}
    apartments_by_ref = {a.reference: a for a in db.scalars(select(Apartment).where(Apartment.reference.in_(apt_refs)))}
    by_id = {s.id: s for s in sources}
    mission_id = (inspection.source_metadata or {}).get("mission_id")

    def order(a: Attachment):
        meta = a.source_metadata or {}
        return (sortie_of.get(meta.get("run_id"), 0), a.filename or "", a.id)

    used: dict = {}
    created = 0
    for attachment in sorted(attachments, key=order):
        source = by_id[attachment.inspection_id]
        building, apartment, status, candidates, facade_ref, floor_ref = _location(
            db, attachment, source.building, source, buildings_by_ref, apartments_by_ref)
        meta = attachment.source_metadata or {}
        photo = InspectionPhoto(
            inspection_id=inspection.id, attachment_id=attachment.id, attachment=attachment,
            run_id=meta.get("run_id") or "", sortie_index=sortie_of.get(meta.get("run_id"), 1),
            capture_order=created, building_id=building.id, building=building,
            apartment_id=apartment.id if apartment else None, apartment=apartment,
            facade_ref=facade_ref, floor_ref=floor_ref, facade_code=naming.facade_code(facade_ref),
            floor_code=naming.floor_code(floor_ref), association_status=status, apartment_candidates=candidates,
            image_sha256=meta.get("image_sha256"), validation_status="not_validated", final_types=[],
            proposed_types=[], proposed_detail={}, business_name="")
        assign_name(db, photo, used)
        _propose(db, provider, photo, mission_id, attachment.filename, cache, identity)
        db.add(photo)
        created += 1
        if created % 200 == 0:
            db.flush()
    db.flush()
    return created


def _result_cache(db: Session) -> dict:
    rows = db.scalars(select(AiAnalysisResult).where(AiAnalysisResult.current.is_(True),
                                                     AiAnalysisResult.provider == "reference")).all()
    return {r.photo_key: r for r in rows}


def sync_all(db: Session, keys: set[str] | None = None) -> dict:
    """Create/refresh business inspections. ``keys`` limits to some missions."""
    admin_id = _admin_id(db)
    provider = _reference_provider()
    identity = _reference_identity(provider)
    cache = _result_cache(db)
    # Findings are loaded lazily per result; preload them once.
    if cache:
        db.scalars(select(AiFinding).where(AiFinding.result_id.in_([r.id for r in cache.values()]))).all()
    children = list(db.scalars(select(Inspection).where(Inspection.source == "simulator")))
    groups: dict[str, list[Inspection]] = {}
    for child in children:
        key = _key_for(child)
        if key and (keys is None or key in keys):
            groups.setdefault(key, []).append(child)
    stats = {"business_inspections": 0, "photos_created": 0}
    for key, members in sorted(groups.items()):
        parent = _ensure_business_inspection(db, key, members, admin_id)
        runs = sorted({(c.source_metadata or {}).get("run_id") for c in members if (c.source_metadata or {}).get("run_id")})
        sortie_of = {r: i + 1 for i, r in enumerate(runs)}
        if parent.source_metadata is None or not parent.source_metadata.get("mission_id"):
            mission_id = key.split(":", 1)[1] if key.startswith("mission:") else None
            parent.source_metadata = {**(parent.source_metadata or {}), "mission_id": mission_id}
        stats["photos_created"] += sync_photos(db, parent, members, provider, cache, sortie_of, identity)
        refresh_business_inspection(db, parent)
        stats["business_inspections"] += 1
    # Manual (non-drone) inspections: their own image attachments.
    if keys is None:
        manual = db.scalars(select(Inspection).where(
            Inspection.source.notin_(["simulator", MISSION_SOURCE]), Inspection.merged_into_id.is_(None))).all()
        for inspection in manual:
            stats["photos_created"] += sync_photos(db, inspection, [inspection], None, {}, {})
    db.flush()
    return stats


def visible_inspections_filter():
    """Inspections shown as business inspections (merged children are hidden)."""
    return or_(Inspection.merged_into_id.is_(None))


def main() -> None:  # pragma: no cover - command line entry
    from ..database import SessionLocal
    with SessionLocal() as db:
        stats = sync_all(db)
        db.commit()
    print(json.dumps(stats))


if __name__ == "__main__":  # pragma: no cover
    main()
