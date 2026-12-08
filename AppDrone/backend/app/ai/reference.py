"""Reference-based defect lookup for the fixed Saada simulation environment.

A global campaign photographed every planned inspection point; each photo was
then examined visually by Claude (Claude Code, multimodal reading of the JPEG)
and the observations were written to ``image_defects.json``. No model runs
here: a new photo is matched to its *permanent inspection point* and receives
the annotations of that point as **suggestions to validate**.

Matching (all must hold, otherwise the photo is ``needs_review`` with the
reason; a missing reference is never turned into « no defect »):
  1. the photo carries a coverage key (building, facade, floor, normalised
     position) known in the reference — the JPEG file name is never used;
  2. the environment asset hash equals the reference ``environment_version``;
  3. the camera position is within ``max_position_m`` and its viewing
     direction within ``max_angle_deg`` of the reference capture;
  4. the correlation of small greyscale thumbnails of the two images is high
     enough (``min_similarity``): it only checks that both images show the
     same view, it never decides a defect class.

This is a lookup in a pre-annotated simulation reference, not a detection
model: a match rate is not a scientific precision.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .provider import ProviderCall, ProviderError, RequestRejected
from .schemas import DEFECT_CLASSES, ImageQuality, ModelAnswer, ModelDefect

CLASS_IDS = {name: index for index, name in enumerate(DEFECT_CLASSES)}  # crack=0 … bulge=4
REFERENCE_VERSION = "reference-1.0"
SIGNATURE_VERSION = "thumb32x18-ncc-1"
CERTAINTY_TO_UNCERTAINTY = {"high": "low", "medium": "medium", "low": "high"}
ReferenceStatus = Literal["defect_detected", "no_defect", "needs_review", "insufficient_quality"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ReferenceDefect(_Strict):
    type: Literal["crack", "leakage", "abscission", "corrosion", "bulge"]
    class_id: int = Field(ge=0, le=4)
    location: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=3, max_length=600)
    certainty: Literal["low", "medium", "high"]

    @model_validator(mode="after")
    def class_id_matches(self):
        if CLASS_IDS[self.type] != self.class_id:
            raise ValueError(f"class_id {self.class_id} does not match {self.type}")
        return self


class ReferencePoint(_Strict):
    point_id: str = Field(pattern=r"^[A-Za-z0-9_.-]+$", max_length=80)
    coverage_key: list = Field(min_length=4, max_length=4)
    building: str
    facade: str
    floor: str
    apartment: str | None = None
    reference_image: str = Field(max_length=300)
    reference_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reference_view_signature: str = Field(pattern=r"^[0-9a-f]{1152}$")
    camera_world_position: list[float] = Field(min_length=3, max_length=3)
    camera_world_orientation_xyzw: list[float] = Field(min_length=4, max_length=4)
    source_mission_id: str
    source_run_id: str
    source_image_name: str
    status: ReferenceStatus
    defect_types: list[str]
    class_ids: list[int]
    defects: list[ReferenceDefect] = Field(default_factory=list, max_length=20)
    justification: str = Field(min_length=3, max_length=1200)
    human_review_status: Literal["pending", "confirmed", "rejected"] = "pending"
    # claude_vision: visual reading by Claude; human_review: class decided by the owner after checking the photo
    # (reference annotation only — the physical nature of the defect is not scientifically confirmed).
    analysis_source: Literal["claude_vision", "human_review"] = "claude_vision"
    analyzed_at: str

    @field_validator("reference_image")
    @classmethod
    def relative_path(cls, value: str) -> str:
        if value.startswith("/") or ".." in Path(value).parts:
            raise ValueError("reference_image must be a relative path inside the reference directory")
        return value

    @model_validator(mode="after")
    def coherent(self):
        names = sorted({d.type for d in self.defects})
        ids = sorted({d.class_id for d in self.defects})
        if self.status == "defect_detected":
            if not self.defects:
                raise ValueError("defect_detected without defects")
            if sorted(self.defect_types) != names or sorted(self.class_ids) != ids:
                raise ValueError("defect_types/class_ids do not match defects")
        else:
            if self.defects or self.class_ids:
                raise ValueError(f"{self.status} must not list defects")
            if self.defect_types != [self.status]:
                raise ValueError(f"defect_types must be [{self.status!r}]")
        if point_id_for(self.coverage_key) != self.point_id:
            raise ValueError("point_id does not match coverage_key")
        return self


class ReferenceFile(_Strict):
    schema_version: Literal["1.0"]
    source: Literal["claude_vision_reference"]
    environment: str
    environment_version: str = Field(pattern=r"^[0-9a-f]{64}$")
    camera: dict = Field(default_factory=dict)
    generated_at: str
    notes: str = ""
    points: dict[str, ReferencePoint]

    @model_validator(mode="after")
    def keys_match(self):
        for key, point in self.points.items():
            if key != point.point_id:
                raise ValueError(f"point key {key} differs from point_id {point.point_id}")
        return self


def _short(ref: str, prefix: str) -> str:
    """'SAADA-PREVIEW-42-B01-FAC4' -> 'FAC4' (the last dash-separated segment)."""
    tail = str(ref).rsplit("-", 1)[-1]
    if not tail.startswith(prefix):
        raise ValueError(f"unexpected reference {ref!r}")
    return tail


def point_id_for(coverage_key) -> str:
    """Permanent identifier of an inspection point from its coverage key.

    The key is [building_ref, facade_ref, floor_ref, normalised position]; the
    position is rounded to 6 decimals so two plans of the same environment give
    the same identifier, whatever the JPEG name of the capture."""
    if isinstance(coverage_key, str):
        coverage_key = json.loads(coverage_key)
    building, facade, floor, sample = coverage_key
    return f"{_short(building, 'B')}_{_short(facade, 'FAC')}_{_short(floor, 'E')}_P{float(sample):.6f}"


SIGNATURE_SIZE = (32, 18)


def view_signature(data: bytes) -> str:
    """32x18 greyscale thumbnail (hex): used only to check that two photos show
    the same view, never to decide a defect class."""
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        grey = image.convert("L").resize(SIGNATURE_SIZE, Image.Resampling.BOX)
        return grey.tobytes().hex()


def similarity(a: str, b: str) -> float:
    """Pearson correlation of two view signatures, clipped to [0, 1]. A uniform
    image (no structure: sky, black frame) has no correlation with anything."""
    x, y = bytes.fromhex(a), bytes.fromhex(b)
    if len(x) != len(y) or not x:
        return 0.0
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((v - mx) ** 2 for v in x)
    syy = sum((v - my) ** 2 for v in y)
    if sxx < n or syy < n:  # standard deviation below 1 grey level: no usable structure
        return 0.0
    sxy = sum((u - mx) * (v - my) for u, v in zip(x, y))
    return max(0.0, min(1.0, sxy / math.sqrt(sxx * syy)))


def angle_deg(q1, q2) -> float:
    """Full relative rotation angle between two camera orientations (xyzw)."""
    n1, n2 = math.sqrt(sum(v * v for v in q1)), math.sqrt(sum(v * v for v in q2))
    if not n1 or not n2:
        return math.inf
    dot = abs(sum(a * b for a, b in zip(q1, q2))) / (n1 * n2)
    return math.degrees(2 * math.acos(max(-1.0, min(1.0, dot))))


def camera_world_pose(meta: dict) -> tuple[list[float], list[float]] | None:
    """World pose of the capture from its sidecar: world = odom - world_to_odom
    (translation only, as recorded by the capture pipeline)."""
    pose = meta.get("camera_pose") or {}
    ctx = meta.get("inspection_context") or {}
    shift = ((ctx.get("coordinate_transform") or {}).get("world_to_odom"))
    position, orientation = pose.get("position"), pose.get("orientation_xyzw")
    if pose.get("frame_id") != "odom" or not (isinstance(shift, list) and len(shift) == 3):
        return None
    if not (isinstance(position, list) and len(position) == 3 and isinstance(orientation, list) and len(orientation) == 4):
        return None
    return [float(p) - float(s) for p, s in zip(position, shift)], [float(v) for v in orientation]


@dataclass
class Match:
    status: Literal["matched", "reference_not_found", "environment_changed", "view_mismatch", "metadata_missing",
                    "reference_unavailable"]
    reason_fr: str
    point_id: str | None = None
    point: ReferencePoint | None = None
    details: dict = field(default_factory=dict)


class ReferenceDefectProvider:
    """Looks up the pre-annotated reference of the inspection point of a photo."""

    name = "reference"

    def __init__(self, path: Path, *, max_position_m: float = 1.0, max_angle_deg: float = 15.0,
                 min_similarity: float = 0.70):
        self.path = Path(path)
        self.max_position_m = max_position_m
        self.max_angle_deg = max_angle_deg
        self.min_similarity = min_similarity
        self._lock = threading.Lock()
        self._cache: tuple[int, str, ReferenceFile] | None = None

    # The engine records provider/model on every result.
    @property
    def model(self) -> str:
        try:
            loaded = self._load(silent=True)
        except (OSError, ValueError):  # unreadable or invalid: must never block API startup
            loaded = None
        return f"image_defects.json@{loaded[1][:12]}" if loaded else "image_defects.json@absent"

    variant = model

    def _load(self, silent: bool = False) -> tuple[ReferenceFile, str] | None:
        try:
            stat = self.path.stat()
        except OSError:
            if silent:
                return None
            raise
        with self._lock:
            if self._cache and self._cache[0] == stat.st_mtime_ns:
                return self._cache[2], self._cache[1]
            raw = self.path.read_bytes()
            parsed = ReferenceFile.model_validate_json(raw)
            digest = hashlib.sha256(raw).hexdigest()
            self._cache = (stat.st_mtime_ns, digest, parsed)
            return parsed, digest

    def status(self) -> dict:
        try:
            loaded = self._load()
        except OSError:
            return {"available": False, "path": str(self.path), "error": "fichier de référence absent"}
        except ValueError as exc:
            return {"available": False, "path": str(self.path), "error": f"référence invalide : {str(exc)[:300]}"}
        ref, digest = loaded
        counts: dict[str, int] = {}
        for p in ref.points.values():
            counts[p.status] = counts.get(p.status, 0) + 1
        return {"available": True, "path": str(self.path), "sha256": digest, "points": len(ref.points),
                "environment_version": ref.environment_version, "by_status": counts,
                "thresholds": {"max_position_m": self.max_position_m, "max_angle_deg": self.max_angle_deg,
                               "min_similarity": self.min_similarity}}

    def reference_image_path(self, point: ReferencePoint) -> Path:
        base = self.path.parent.resolve()
        image = (base / point.reference_image).resolve()
        image.relative_to(base)  # ValueError outside the reference directory
        return image

    def match(self, meta: dict, data: bytes) -> Match:
        try:
            loaded = self._load()
        except (OSError, ValueError) as exc:
            return Match("reference_unavailable", f"Base de référence indisponible ou invalide ({type(exc).__name__}).")
        ref, _digest = loaded
        ctx = meta.get("inspection_context") or {}
        try:
            point_id = point_id_for(ctx.get("coverage_key"))
        except (TypeError, ValueError, json.JSONDecodeError):
            return Match("metadata_missing", "La photo ne porte pas de point d’inspection permanent (coverage_key).")
        point = ref.points.get(point_id)
        if point is None:
            return Match("reference_not_found", f"Point {point_id} absent de la base de référence.", point_id)
        details: dict = {}
        if ctx.get("asset_sha256") != ref.environment_version:
            return Match("environment_changed", "L’environnement simulé de la photo diffère de celui de la référence.",
                         point_id, point, {"photo_environment": ctx.get("asset_sha256")})
        pose = camera_world_pose(meta)
        if pose is None:
            return Match("metadata_missing", "Pose de la caméra absente : correspondance non vérifiable.", point_id, point)
        distance = math.dist(pose[0], point.camera_world_position)
        angle = angle_deg(pose[1], point.camera_world_orientation_xyzw)
        sim = similarity(view_signature(data), point.reference_view_signature)
        details = {"position_error_m": round(distance, 3), "orientation_error_deg": round(angle, 2),
                   "view_similarity": round(sim, 3)}
        problems = []
        if distance > self.max_position_m:
            problems.append(f"position à {distance:.2f} m de la référence (max {self.max_position_m} m)")
        if angle > self.max_angle_deg:
            problems.append(f"orientation à {angle:.1f}° (max {self.max_angle_deg}°)")
        if sim < self.min_similarity:
            problems.append(f"vue trop différente (similarité {sim:.2f} < {self.min_similarity})")
        if problems:
            return Match("view_mismatch", "Cadrage incompatible avec la référence : " + " ; ".join(problems) + ".",
                         point_id, point, details)
        return Match("matched", f"Correspondance vérifiée avec le point {point_id}.", point_id, point, details)

    def analyze_photo(self, meta: dict, data: bytes) -> tuple[ModelAnswer, dict]:
        match = self.match(meta, data)
        info = {"method": "reference_lookup", "reference_version": REFERENCE_VERSION, "match_status": match.status,
                "reason_fr": match.reason_fr, "point_id": match.point_id, **match.details}
        if match.point is not None:
            info |= {"reference_image": match.point.reference_image, "reference_sha256": match.point.reference_sha256,
                     "reference_mission_id": match.point.source_mission_id,
                     "reference_run_id": match.point.source_run_id,
                     "reference_status": match.point.status,
                     "reference_human_review_status": match.point.human_review_status,
                     "reference_analysis_source": match.point.analysis_source,
                     "building": match.point.building, "facade": match.point.facade, "floor": match.point.floor}
        disclaimer = ("Correspondance avec une référence préannotée de simulation (analyse visuelle Claude, "
                      "à valider) — ce n’est pas une détection IA en temps réel.")
        if match.status != "matched":
            if match.status == "reference_unavailable":
                raise ProviderUnavailableError(match.reason_fr)
            answer = ModelAnswer(status="needs_review", defects=[],
                                 image_quality=ImageQuality(level="acceptable", issues=[]),
                                 overall_uncertainty="high", needs_human_review=True,
                                 summary_fr=f"{match.reason_fr} Vérification humaine nécessaire. {disclaimer}"[:600])
            return answer, info
        point = match.point
        if point.status == "defect_detected":
            defects = [ModelDefect(class_name=d.type, description_fr=d.description, visual_location_fr=d.location,
                                   uncertainty=CERTAINTY_TO_UNCERTAINTY[d.certainty],
                                   visual_cues=[f"référence {point.point_id}"]) for d in point.defects]
            answer = ModelAnswer(status="defects_found", defects=defects,
                                 image_quality=ImageQuality(level="good", issues=[]),
                                 overall_uncertainty=max((d.uncertainty for d in defects),
                                                         key=["low", "medium", "high"].index),
                                 needs_human_review=True,
                                 summary_fr=(f"{len(defects)} anomalie(s) de référence au point {point.point_id}. "
                                             f"{disclaimer}")[:600])
        elif point.status == "no_defect":
            answer = ModelAnswer(status="no_defect", defects=[], image_quality=ImageQuality(level="good", issues=[]),
                                 overall_uncertainty="medium", needs_human_review=True,
                                 summary_fr=f"Aucun défaut visible dans la référence du point {point.point_id}. {disclaimer}"[:600])
        elif point.status == "insufficient_quality":
            answer = ModelAnswer(status="insufficient_quality", defects=[],
                                 image_quality=ImageQuality(level="poor", issues=["référence inexploitable"]),
                                 overall_uncertainty="high", needs_human_review=True,
                                 summary_fr=f"Photo de référence inexploitable au point {point.point_id}. {disclaimer}"[:600])
        else:
            answer = ModelAnswer(status="needs_review", defects=[],
                                 image_quality=ImageQuality(level="acceptable", issues=[]),
                                 overall_uncertainty="high", needs_human_review=True,
                                 summary_fr=f"Référence incertaine au point {point.point_id} : vérification humaine. {disclaimer}"[:600])
        return answer, info

    # The Groq-shaped interface is not used for this provider.
    def analyze(self, jpeg: bytes, *, tile: bool) -> ProviderCall:  # pragma: no cover - guard
        raise RequestRejected("Le fournisseur de référence a besoin des métadonnées de la photo.")


class ProviderUnavailableError(ProviderError):
    """The reference file is missing or invalid: retry later, never « no defect »."""

    retryable = True
    code = "reference_unavailable"
