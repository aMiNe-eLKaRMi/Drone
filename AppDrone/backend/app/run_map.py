"""Map reconstructed by the drone's sensors for one run (Phase 4).

Distinct from the architectural Résidence Saada model: this is the OctoMap
built in flight from the depth camera (occupied 0.2 m voxels), plus the
planned trajectory, the flown trajectory and the estimated positions, all in
the run's navigation frame (`odom`). Everything is read from the run's own
files; nothing is interpolated or invented. Missing pieces are reported as
unavailable. Administrators only (the map shows the whole route).
"""
import csv
import json
import re
import struct

from fastapi import APIRouter, Depends, HTTPException

from .config import settings
from .models import User
from .security import administrator

router = APIRouter(prefix="/saada", tags=["Résidence Saada"])
MAX_POINTS = 20000
MAX_PATH = 3000


def _run_dir(mission_id: str, run_id: str):
    if not re.fullmatch(r"[0-9a-f-]{36}", mission_id) or not re.fullmatch(r"full_inspection_[0-9]{8}_[0-9]{6}_[0-9]+", run_id):
        raise HTTPException(422, "Référence de run invalide.")
    root = settings.simulator_runs_path.resolve()
    run = (root / run_id).resolve()
    try:
        run.relative_to(root)
        manifest = json.loads((run / "app_mission.json").read_text())
    except (ValueError, OSError, json.JSONDecodeError):
        raise HTTPException(404, "Run de mission introuvable.")
    if manifest.get("mission_id") != mission_id:
        raise HTTPException(404, "Ce run n’appartient pas à la mission.")
    return run


def read_ply_points(path):
    data = path.read_bytes()
    end = data.index(b"end_header\n") + len(b"end_header\n")
    header = data[:end].decode("ascii", "replace").splitlines()
    count = next(int(line.split()[-1]) for line in header if line.startswith("element vertex"))
    props = [line.split() for line in header if line.startswith("property")]
    kinds = {"float": "f", "float32": "f", "double": "d", "uchar": "B", "uint8": "B", "int": "i", "uint": "I"}
    layout = "<" + "".join(kinds[p[1]] for p in props)
    names = [p[-1] for p in props]
    ix, iy, iz = names.index("x"), names.index("y"), names.index("z")
    size = struct.calcsize(layout)
    return [(row[ix], row[iy], row[iz]) for row in struct.iter_unpack(layout, data[end:end + size * count])]


def downsample(points, voxel=0.4, limit=MAX_POINTS):
    seen = {}
    for p in points:
        seen.setdefault((int(p[0] // voxel), int(p[1] // voxel), int(p[2] // voxel)), p)
    kept = list(seen.values())
    if len(kept) > limit:
        step = len(kept) / limit
        kept = [kept[int(i * step)] for i in range(limit)]
    return kept


def read_path(path):
    try:
        with path.open(newline="") as handle:
            rows = [(float(r["x_m"]), float(r["y_m"]), float(r["z_m"])) for r in csv.DictReader(handle)]
    except (OSError, KeyError, ValueError):
        return []
    if len(rows) > MAX_PATH:
        step = len(rows) / MAX_PATH
        rows = [rows[int(i * step)] for i in range(MAX_PATH)]
    return [[round(v, 3) for v in r] for r in rows]


@router.get("/missions/{mission_id}/runs/{run_id}/map")
def run_map(mission_id: str, run_id: str, actor: User = Depends(administrator)):
    run = _run_dir(mission_id, run_id)
    result = {"run_id": run_id, "frame": "odom (repère de navigation du run)",
              "octomap": {"available": False}, "planned": [], "flown": [], "estimated": [],
              "flown_source": None}
    ply = run / "analysis/octomap.ply"
    if ply.is_file():
        try:
            points = read_ply_points(ply)
            kept = downsample(points)
            result["octomap"] = {"available": True, "voxels": int(len(points)), "shown": int(len(kept)),
                                 "resolution_m": 0.2, "display_voxel_m": 0.4,
                                 "points": [[round(v, 2) for v in p] for p in kept]}
        except (OSError, ValueError, StopIteration, KeyError):
            result["octomap"] = {"available": False, "reason": "fichier de carte illisible"}
    else:
        result["octomap"]["reason"] = "carte non exportée pour ce run (export ajouté le 1er déc. 2026)"
    try:
        plan = json.loads((run / "coverage_plan.json").read_text())
        result["planned"] = [[round(w["x"], 3), round(w["y"], 3), round(w["z"], 3)] for w in plan.get("waypoints", [])]
    except (OSError, json.JSONDecodeError, KeyError):
        pass
    flown = read_path(run / "analysis/navigation_position.csv")
    if flown:
        result["flown"], result["flown_source"] = flown, "position de navigation du run"
    result["estimated"] = read_path(run / "analysis/local_position.csv")
    return result
