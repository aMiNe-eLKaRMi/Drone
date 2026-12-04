"""Strict data contracts of the facade defect analysis.

Two layers:
* ``ModelAnswer`` is what the vision model must return. It is validated
  strictly; anything else is an *invalid response*, never "no defect".
* ``AnalysisRecord`` is what AppDrone stores and shows: the model answer plus
  provenance (provider, model, prompt version, timings) added by the server.

Coordinates are normalised to the analysed image (0..1, origin top-left).
The model's ``uncertainty`` is its own declaration: it is stored as a
qualitative level and must never be presented as a calibrated probability.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DEFECT_CLASSES = ("crack", "leakage", "abscission", "corrosion", "bulge")
DefectClass = Literal["crack", "leakage", "abscission", "corrosion", "bulge"]
AnalysisStatus = Literal["defects_found", "no_defect", "needs_review", "insufficient_quality"]
Level = Literal["low", "medium", "high"]
AnalysisMode = Literal["standard", "detailed", "adaptive"]

CLASS_LABELS_FR = {
    "crack": "Fissure",
    "leakage": "Infiltration / humidité",
    "abscission": "Décollement de matériau",
    "corrosion": "Corrosion",
    "bulge": "Gonflement",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BBox(_Strict):
    """Normalised box: x, y = top-left corner; w, h = size; all in [0, 1]."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def inside_image(self):
        # A small tolerance absorbs rounding; anything beyond is clipped,
        # never stretched or invented.
        if self.x + self.w > 1.0005 or self.y + self.h > 1.0005:
            raise ValueError("bounding box extends outside the image")
        self.w = min(self.w, 1 - self.x)
        self.h = min(self.h, 1 - self.y)
        return self

    def area(self) -> float:
        return self.w * self.h

    def iou(self, other: "BBox") -> float:
        ix = max(0.0, min(self.x + self.w, other.x + other.w) - max(self.x, other.x))
        iy = max(0.0, min(self.y + self.h, other.y + other.h) - max(self.y, other.y))
        inter = ix * iy
        union = self.area() + other.area() - inter
        return inter / union if union > 0 else 0.0


class ModelDefect(_Strict):
    class_name: DefectClass
    description_fr: str = Field(min_length=3, max_length=600)
    visual_location_fr: str = Field(min_length=2, max_length=200)
    bbox: BBox | None = None
    visual_cues: list[str] = Field(default_factory=list, max_length=8)
    uncertainty: Level

    @field_validator("visual_cues")
    @classmethod
    def short_cues(cls, cues: list[str]) -> list[str]:
        return [c.strip()[:120] for c in cues if c and c.strip()]


class ImageQuality(_Strict):
    level: Literal["good", "acceptable", "poor", "unusable"]
    issues: list[str] = Field(default_factory=list, max_length=8)


class ModelAnswer(_Strict):
    """Exact answer expected from the vision model (see prompt.SCHEMA)."""

    # Written first by the model (schema order): describe, then decide.
    observations_fr: list[str] = Field(default_factory=list, max_length=12)
    status: AnalysisStatus
    defects: list[ModelDefect] = Field(default_factory=list, max_length=20)
    image_quality: ImageQuality
    overall_uncertainty: Level
    needs_human_review: bool
    regions_to_inspect: list[BBox] = Field(default_factory=list, max_length=4)
    summary_fr: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def coherent(self):
        if self.status == "defects_found" and not self.defects:
            raise ValueError("status defects_found without any defect")
        if self.status in ("no_defect", "insufficient_quality") and self.defects:
            raise ValueError(f"status {self.status} must not list defects")
        if self.status == "insufficient_quality" and self.image_quality.level not in ("poor", "unusable"):
            raise ValueError("insufficient_quality requires poor or unusable image quality")
        if self.status == "needs_review":
            self.needs_human_review = True
        return self


class FindingOut(BaseModel):
    id: int
    class_name: str
    class_label: str
    description_fr: str
    visual_location_fr: str
    bbox: dict | None
    visual_cues: list[str]
    uncertainty: str | None
    origin: Literal["model", "manual"]
    review_status: Literal["pending", "confirmed", "rejected"]
    original_class_name: str | None = None
    reviewer_note: str = ""
    anomaly_id: int | None = None
    reviewed_at: datetime | None = None


class AnalysisRecord(BaseModel):
    """Stored analysis of one photo, as returned by the API."""

    id: int
    photo_key: str
    image_sha256: str
    status: AnalysisStatus
    provider: str
    model: str
    prompt_version: str
    mode: AnalysisMode
    preprocess_version: str
    image_quality: dict
    overall_uncertainty: str
    needs_human_review: bool
    summary_fr: str
    analyzed_at: datetime
    processing_ms: int
    requests_count: int
    prompt_tokens: int
    completion_tokens: int
    findings: list[FindingOut]
    disclaimer: str = (
        "Résultat d’un modèle de vision généraliste : il propose des candidats à vérifier. "
        "L’incertitude affichée est déclarée par le modèle, ce n’est pas une probabilité calibrée. "
        "Aucune anomalie n’est retenue sans validation humaine."
    )


class JobCreate(_Strict):
    """Selection of photos to analyse. Exactly one selector is used."""

    mode: AnalysisMode = "standard"
    photo_keys: list[str] = Field(default_factory=list, max_length=2000)
    scope: Literal["photos", "mission", "building", "facade", "unanalyzed", "failed"] = "photos"
    mission_id: str | None = Field(default=None, pattern=r"^[0-9a-f-]{36}$")
    building_ref: str | None = Field(default=None, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    facade_ref: str | None = Field(default=None, max_length=60, pattern=r"^[A-Za-z0-9_-]+$")
    force: bool = False  # re-analyse even when a cached result exists
    confirm_mass: bool = False  # explicit confirmation above the mass threshold
    idempotency_key: str | None = Field(default=None, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")


class FindingReview(_Strict):
    decision: Literal["confirm", "reject", "reset"]
    class_name: DefectClass | None = None
    bbox: BBox | None = None
    description_fr: str | None = Field(default=None, max_length=600)
    note: str = Field(default="", max_length=500)


class ManualFinding(_Strict):
    class_name: DefectClass
    description_fr: str = Field(min_length=3, max_length=600)
    visual_location_fr: str = Field(default="Indiquée manuellement", max_length=200)
    bbox: BBox | None = None
    note: str = Field(default="", max_length=500)
