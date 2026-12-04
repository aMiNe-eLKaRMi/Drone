"""Read-only gallery of an archived campaign, served from DataSum (ISS-39).

The runs of campaign ``c880868e`` were erased on 29 Nov; their validated photos
survive in DataSum (one photo per inspection point, with the original sidecar,
SHA-256 fingerprints and the checkpoint provenance, see DataSum/README.md).

Rules applied here:
* DataSum is mounted read-only and is never written, moved or copied: the
  full image is streamed from it and thumbnails are resized in memory only.
* A photo is listed for a mission only if its own sidecar names that mission.
* Every image is checked against the SHA-256 of ``index.csv`` before it is
  served; a mismatch is refused, never shown.
* Associations are reported only when they can be proven from the stored
  metadata. Anything else is reported as unknown ("à confirmer"):
  - building / facade / floor: from the checkpoint coverage key;
  - apartment: DataSum records ``to_confirm`` for every photo, so only the
    candidates in the camera field are listed, never one apartment;
  - anomaly: linked only when the anomaly carries the same run AND the same
    coverage key as the photo; an anomaly on the same point from another run
    is reported separately, because the photo it was detected on is not kept.
"""
import csv
import hashlib
import io
import json
import re
import threading
from collections import OrderedDict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Anomaly, Building, User
from .nomenclature import building_label
from .security import administrator

router = APIRouter(prefix="/saada", tags=["Résidence Saada"])

MISSION_RE = re.compile(r"[0-9a-f-]{36}")
PHOTO_RE = re.compile(r"B\d{2}_FAC\d+_E\d{2}_p[0-9.]+\.jpg")
THUMB_WIDTH = 320
_lock = threading.Lock()
_index_cache: dict = {}
_verified: dict = {}
_thumbs: "OrderedDict[str, bytes]" = OrderedDict()
THUMB_CACHE_ENTRIES = 600


def _root() -> Path:
    return settings.simulator_datasum_path


def _sidecar(root: Path, relative: str) -> dict:
    try:
        path = (root / relative).resolve()
        path.relative_to(root.resolve())
        return json.loads(path.read_text())
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def _archives() -> list[Path]:
    """The historical root, then each campaign exported to its own sub-folder."""
    root = _root()
    try:
        campaigns = sorted(p for p in root.glob("campagne_*") if p.is_dir() and not p.is_symlink())
    except OSError:
        campaigns = []
    return [path for path in (root, *campaigns) if (path / "index.csv").is_file()]


def _read_index(archive: Path) -> list[dict]:
    photos = []
    with (archive / "index.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            name = row.get("photo", "")
            if not PHOTO_RE.fullmatch(name):
                continue
            sidecar = _sidecar(archive, row.get("sidecar", ""))
            context = sidecar.get("inspection_context") or {}
            references = context.get("mission_target_references") or {}
            mission = str(context.get("mission_id") or "").removeprefix("appdrone_")
            photos.append({
                "name": name,
                "mission_id": mission or None,
                "coverage_key": row.get("coverage_key") or None,
                "building_ref": row.get("building") or None,
                "facade_ref": row.get("facade") or None,
                "floor_ref": row.get("floor") or None,
                "point_sample": row.get("point_sample") or None,
                "apartment_association": row.get("apartment_association") or "to_confirm",
                "apartment_candidates": list(references.get("apartment_candidates") or []),
                "source_run": row.get("source_run") or None,
                "request_id": row.get("request_id") or None,
                "image_sha256": row.get("image_sha256") or None,
                "pose_error_m": float(row["pose_error_m"]) if row.get("pose_error_m") else None,
                "validation": row.get("validation") or None,
                "checkpoint_history": row.get("checkpoint_history") or None,
                "phase": sidecar.get("phase"),
                "stamp_ns": sidecar.get("stamp"),
                "archive": archive,
            })
    return photos


def load_index() -> dict:
    """Photos keyed by (mission, name): file names repeat across campaigns."""
    archives, signature = [], []
    for archive in _archives():
        try:
            stat = (archive / "index.csv").stat()
        except OSError:
            continue
        archives.append(archive)
        signature.append((str(archive), stat.st_mtime_ns, stat.st_size))
    if not archives:
        return {"available": False, "photos": {}, "order": []}
    key = tuple(signature)
    with _lock:
        if _index_cache.get("key") == key:
            return _index_cache["value"]
    photos: dict = {}
    for archive in archives:
        for photo in _read_index(archive):
            photos.setdefault((photo["mission_id"], photo["name"]), photo)
    value = {"available": True, "photos": photos, "order": list(photos)}
    with _lock:
        _index_cache.update(key=key, value=value)
    return value


def _photo(mission_id: str, name: str) -> dict:
    if not MISSION_RE.fullmatch(mission_id) or not PHOTO_RE.fullmatch(name):
        raise HTTPException(422, "Référence de photo archivée invalide.")
    photo = load_index()["photos"].get((mission_id, name))
    if not photo:
        raise HTTPException(404, "Cette photo n’appartient pas aux archives de la mission.")
    return photo


def _verified_bytes(photo: dict) -> bytes:
    root = photo["archive"]
    path = (root / photo["name"]).resolve()
    try:
        path.relative_to(root.resolve())
        data = path.read_bytes()
    except (OSError, ValueError):
        raise HTTPException(404, "Photo archivée introuvable.")
    digest = hashlib.sha256(data).hexdigest()
    if not photo["image_sha256"] or digest != photo["image_sha256"]:
        raise HTTPException(409, "Empreinte de la photo archivée différente de l’index DataSum : photo non servie.")
    return data


def _thumbnail(photo: dict) -> bytes:
    key = f"{photo['name']}:{photo['image_sha256']}"
    with _lock:
        if key in _thumbs:
            _thumbs.move_to_end(key)
            return _thumbs[key]
    from PIL import Image
    data = _verified_bytes(photo)
    with Image.open(io.BytesIO(data)) as image:
        image = image.convert("RGB")
        image.thumbnail((THUMB_WIDTH, THUMB_WIDTH * 3 // 4))
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=78, optimize=True)
    thumb = out.getvalue()
    with _lock:
        _thumbs[key] = thumb
        while len(_thumbs) > THUMB_CACHE_ENTRIES:
            _thumbs.popitem(last=False)
    return thumb


def _labels(db: Session) -> dict:
    """Building reference -> display label (« Bâtiment A »), as elsewhere in the app."""
    return {b.reference: building_label(b) for b in db.scalars(select(Building)).all() if b.reference}


def _anomaly_links(db: Session, mission_id: str) -> dict:
    """coverage_key -> anomalies of this mission carrying that key."""
    links: dict = {}
    rows = db.scalars(select(Anomaly).where(Anomaly.external_reference.like("full_inspection_%"))).all()
    for anomaly in rows:
        meta = anomaly.source_metadata or {}
        if meta.get("mission_id") != mission_id:
            continue
        key = meta.get("coverage_key")
        if not key:
            continue
        links.setdefault(key, []).append({
            "anomaly_id": anomaly.id, "inspection_id": anomaly.inspection_id, "status": anomaly.status,
            "class_name": meta.get("class_name"), "confidence": meta.get("confidence"),
            "run_id": meta.get("run_id"), "detection_id": meta.get("detection_id"),
        })
    return links


@router.get("/missions/{mission_id}/archive")
def archived_gallery(mission_id: str, offset: int = Query(0, ge=0), limit: int = Query(60, ge=1, le=200),
                     building: str | None = None, actor: User = Depends(administrator),
                     db: Session = Depends(get_db)):
    if not MISSION_RE.fullmatch(mission_id):
        raise HTTPException(422, "Identifiant de mission invalide.")
    index = load_index()
    mine = [index["photos"][key] for key in index["order"] if key[0] == mission_id]
    names = mine
    mission_total = len(names)
    if building:
        names = [p for p in names if p["building_ref"] == building]
    links = _anomaly_links(db, mission_id) if names else {}
    labels = _labels(db)
    items = []
    for source in names[offset:offset + limit]:
        photo = {k: v for k, v in source.items() if k != "archive"}
        same_point = links.get(photo["coverage_key"], [])
        photo["anomalies_same_run"] = [a for a in same_point if a["run_id"] == photo["source_run"]]
        photo["anomalies_other_runs"] = [a for a in same_point if a["run_id"] != photo["source_run"]]
        photo["building_label"] = labels.get(photo["building_ref"])
        items.append(photo)
    buildings = sorted({p["building_ref"] for p in mine if p["building_ref"]})
    return {"available": bool(index["available"] and mission_total), "source": "DataSum",
            "read_only": True, "mission_id": mission_id, "total": len(names), "mission_total": mission_total, "offset": offset,
            "limit": limit, "buildings": [{"reference": b, "label": labels.get(b)} for b in buildings],
            "items": items,
            "notice": ("Photos validées de la campagne, archivées dans DataSum (une par point d’inspection). "
                       "Les runs d’origine ne sont plus consultables ici ; trajectoires et vidéos ne sont pas "
                       "disponibles. Le logement exact reste à confirmer.")}


@router.get("/missions/{mission_id}/archive/frames/{name}")
def archived_frame(mission_id: str, name: str, thumbnail: bool = False, actor: User = Depends(administrator)):
    photo = _photo(mission_id, name)
    data = _thumbnail(photo) if thumbnail else _verified_bytes(photo)
    return Response(data, media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600",
                             "Content-Disposition": f'inline; filename="{name}"',
                             "X-Archive-SHA256": photo["image_sha256"] or ""})
