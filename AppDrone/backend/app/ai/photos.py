"""Photos that can be analysed: accepted captures of simulator runs.

``run/<mission>/<run_id>/<name>`` designates a capture kept in a run's
``inspection_frames``, whose ``app_mission.json`` names the mission.

The source is never written. Associations come from stored metadata only;
the apartment always stays "to confirm" unless the metadata proves it.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path

from fastapi import HTTPException

from ..config import settings

RUN_RE = re.compile(r"full_inspection_[0-9]{8}_[0-9]{6}_[0-9]+")
FRAME_RE = re.compile(r"[A-Za-z0-9_.-]+\.jpg")
MISSION_RE = re.compile(r"[0-9a-f-]{36}")
_lock = threading.Lock()
_run_cache: dict = {}


def _public(photo: dict) -> dict:
    return {k: v for k, v in photo.items() if k != "path"}


def _scan_run(run: Path) -> list[dict]:
    try:
        mission = str(json.loads((run / "app_mission.json").read_text()).get("mission_id") or "")
    except (OSError, ValueError):
        return []
    if not MISSION_RE.fullmatch(mission):
        return []
    photos = []
    for sidecar in sorted((run / "inspection_frames").glob("*.json")):
        image = sidecar.with_suffix(".jpg")
        if not FRAME_RE.fullmatch(image.name) or not image.is_file():
            continue
        try:
            meta = json.loads(sidecar.read_text())
        except (OSError, ValueError):
            continue
        if not meta.get("accepted"):
            continue
        refs = (meta.get("inspection_context") or {}).get("mission_target_references") or {}
        refs = refs if isinstance(refs, dict) else {}
        photos.append({
            "key": f"run/{mission}/{run.name}/{image.name}", "source": "run", "mission_id": mission,
            "run_id": run.name, "name": image.name, "building_ref": refs.get("building_ref"),
            "facade_ref": refs.get("facade_ref"), "floor_ref": refs.get("floor_ref"), "point_sample": None,
            "coverage_key": refs.get("coverage_key"), "phase": meta.get("phase"),
            "apartment_association": refs.get("apartment_association") or "to_confirm",
            "apartment_candidates": list(refs.get("apartment_candidates") or []),
            "image_sha256": meta.get("image_sha256"), "path": image,
        })
    return photos


def read_metadata(photo: dict) -> dict:
    """Capture sidecar of a run photo (read-only); {} when there is none."""
    path = photo.get("path")
    if photo.get("source") != "run" or not isinstance(path, Path):
        return {}
    try:
        meta = json.loads(path.with_suffix(".json").read_text())
    except (OSError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def run_photos() -> list[dict]:
    root = settings.simulator_runs_path
    try:
        runs = sorted(p for p in root.iterdir() if RUN_RE.fullmatch(p.name) and p.is_dir() and not p.is_symlink())
    except OSError:
        return []
    out = []
    for run in runs:
        try:
            frames = run / "inspection_frames"
            signature = frames.stat().st_mtime_ns
        except OSError:
            continue
        with _lock:
            cached = _run_cache.get(run.name)
        if not cached or cached[0] != signature:
            cached = (signature, _scan_run(run))
            with _lock:
                _run_cache[run.name] = cached
        out.extend(cached[1])
    return out


def all_photos() -> list[dict]:
    return run_photos()


def by_key() -> dict[str, dict]:
    return {p["key"]: p for p in all_photos()}


def resolve(key: str) -> dict:
    parts = key.split("/")
    if (parts[0] == "run" and len(parts) == 4 and MISSION_RE.fullmatch(parts[1])
          and RUN_RE.fullmatch(parts[2]) and FRAME_RE.fullmatch(parts[3])):
        photo = next((p for p in run_photos() if p["key"] == key), None)
    else:
        raise HTTPException(422, "Référence de photo invalide.")
    if not photo:
        raise HTTPException(404, "Photo introuvable.")
    return photo


def read_bytes(photo: dict) -> tuple[bytes, str]:
    """Bytes and SHA-256 of the original photo; a fingerprint mismatch is refused."""
    path: Path = photo["path"]
    root = settings.simulator_runs_path.resolve()
    try:
        path.resolve().relative_to(root)
        data = path.read_bytes()
    except (OSError, ValueError):
        raise HTTPException(404, "Capture introuvable.")
    digest = hashlib.sha256(data).hexdigest()
    if photo.get("image_sha256") and photo["image_sha256"] != digest:
        raise HTTPException(409, "Empreinte de la capture différente de son fichier de métadonnées.")
    return data, digest


public = _public
