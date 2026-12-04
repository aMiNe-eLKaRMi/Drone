"""Image preparation and result geometry for the vision analysis.

Pure functions only (Pillow, no network, no database), so they are unit tested.

* The original photo is never modified: a re-encoded copy without metadata
  (EXIF, comments) is what leaves the server.
* Detailed mode cuts the photo into overlapping tiles. Each tile is enlarged
  to the model's working size so that thin cracks cover more of the model's
  image patches; the enlargement adds no information and is documented as such.
* Tile boxes are re-projected into the original image, then duplicates of the
  same class are merged.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

from .schemas import BBox, ModelAnswer, ModelDefect

PREPROCESS_VERSION = "pre-v1"  # max side 1280, JPEG q90, 2x2 tiles, 20 % overlap
MAX_SIDE = 1280
JPEG_QUALITY = 90
GRID = (2, 2)
OVERLAP = 0.20
MAX_BYTES = 15 * 1024 * 1024  # below Groq's documented 20 MB request limit
LEVEL_RANK = {"low": 0, "medium": 1, "high": 2}


class UnreadableImage(ValueError):
    """Corrupted or unsupported file: reported, never analysed."""


@dataclass(frozen=True)
class Tile:
    index: int
    x: float  # normalised origin and size in the original image
    y: float
    w: float
    h: float

    def contains_region(self, box: BBox) -> float:
        ix = max(0.0, min(self.x + self.w, box.x + box.w) - max(self.x, box.x))
        iy = max(0.0, min(self.y + self.h, box.y + box.h) - max(self.y, box.y))
        return ix * iy / box.area() if box.area() else 0.0


def open_image(data: bytes) -> Image.Image:
    if not data:
        raise UnreadableImage("fichier vide")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise UnreadableImage(f"image illisible ({type(exc).__name__})") from exc
    if image.width < 64 or image.height < 64:
        raise UnreadableImage("image trop petite (moins de 64 pixels)")
    return image.convert("RGB")


def quality_metrics(image: Image.Image) -> dict:
    """Cheap local indicators, stored with the result (not a verdict on their own)."""
    gray = image.convert("L")
    small = gray.copy()
    small.thumbnail((640, 640))
    brightness = ImageStat.Stat(small).mean[0]
    contrast = ImageStat.Stat(small).stddev[0]
    edges = ImageStat.Stat(small.filter(ImageFilter.FIND_EDGES)).var[0]
    issues = []
    if brightness < 35:
        issues.append("très sombre")
    elif brightness > 225:
        issues.append("surexposée")
    if contrast < 12:
        issues.append("contraste très faible")
    if edges < 15:
        issues.append("netteté très faible")
    return {"width": image.width, "height": image.height, "brightness": round(brightness, 1),
            "contrast": round(contrast, 1), "edge_variance": round(edges, 1), "local_issues": issues}


def locally_unusable(metrics: dict) -> bool:
    """Only blatant cases are refused locally (saves a request); others go to the model."""
    return metrics["contrast"] < 4 or metrics["brightness"] < 8 or metrics["brightness"] > 250


def encode(image: Image.Image, max_side: int = MAX_SIDE, upscale: bool = False) -> bytes:
    scale = max_side / max(image.size)
    if scale < 1 or (upscale and scale > 1):
        size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
        image = image.resize(size, Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)  # no exif= : metadata dropped
    data = out.getvalue()
    if len(data) > MAX_BYTES:
        raise UnreadableImage("image trop volumineuse après compression")
    return data


def tiles(grid: tuple[int, int] = GRID, overlap: float = OVERLAP) -> list[Tile]:
    cols, rows = grid
    w = min(1.0, (1 + overlap * (cols - 1)) / cols)
    h = min(1.0, (1 + overlap * (rows - 1)) / rows)
    step_x = (1 - w) / (cols - 1) if cols > 1 else 0
    step_y = (1 - h) / (rows - 1) if rows > 1 else 0
    return [Tile(r * cols + c, round(c * step_x, 6), round(r * step_y, 6), round(w, 6), round(h, 6))
            for r in range(rows) for c in range(cols)]


def crop(image: Image.Image, tile: Tile) -> Image.Image:
    box = (round(tile.x * image.width), round(tile.y * image.height),
           round((tile.x + tile.w) * image.width), round((tile.y + tile.h) * image.height))
    return image.crop(box)


def reproject(box: BBox | None, tile: Tile) -> BBox | None:
    if box is None:
        return None
    return BBox(x=min(1.0, tile.x + box.x * tile.w), y=min(1.0, tile.y + box.y * tile.h),
                w=box.w * tile.w, h=box.h * tile.h)


TILE_NAMES = {0: "partie supérieure gauche", 1: "partie supérieure droite",
              2: "partie inférieure gauche", 3: "partie inférieure droite"}


def _overlaps(a: BBox, b: BBox) -> bool:
    inter_x = max(0.0, min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    inter_y = max(0.0, min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
    inter = inter_x * inter_y
    smaller = min(a.area(), b.area())
    return a.iou(b) >= 0.3 or (smaller > 0 and inter / smaller >= 0.6)


def merge_defects(defects: list[ModelDefect]) -> list[ModelDefect]:
    """Merge duplicates of the same class (overlapping boxes, or both without box)."""
    kept: list[ModelDefect] = []
    for defect in sorted(defects, key=lambda d: LEVEL_RANK[d.uncertainty]):
        duplicate = next((k for k in kept if k.class_name == defect.class_name and (
            (k.bbox is None and defect.bbox is None) or
            (k.bbox is not None and defect.bbox is not None and _overlaps(k.bbox, defect.bbox)))), None)
        if duplicate is None:
            kept.append(defect)
        elif duplicate.bbox is not None and defect.bbox is not None:
            a, b = duplicate.bbox, defect.bbox
            x0, y0 = min(a.x, b.x), min(a.y, b.y)
            x1, y1 = max(a.x + a.w, b.x + b.w), max(a.y + a.h, b.y + b.h)
            duplicate.bbox = BBox(x=x0, y=y0, w=x1 - x0, h=y1 - y0)
            duplicate.visual_cues = list(dict.fromkeys(duplicate.visual_cues + defect.visual_cues))[:8]
    return kept


def combine(full: ModelAnswer | None, tile_answers: list[tuple[Tile, ModelAnswer]]) -> ModelAnswer:
    """One answer for the photo from the full-image answer and/or tile answers."""
    answers = ([full] if full else []) + [a for _, a in tile_answers]
    if not answers:
        raise ValueError("no answer to combine")
    defects = list(full.defects) if full else []
    for tile, answer in tile_answers:
        for d in answer.defects:
            location = d.visual_location_fr if d.bbox else f"{TILE_NAMES.get(tile.index, 'portion')} : {d.visual_location_fr}"
            defects.append(d.model_copy(update={"bbox": reproject(d.bbox, tile), "visual_location_fr": location[:200]}))
    defects = merge_defects(defects)
    statuses = {a.status for a in answers}
    if defects:
        status = "defects_found"
    elif "needs_review" in statuses:
        status = "needs_review"
    elif (full and full.status == "insufficient_quality") or statuses == {"insufficient_quality"}:
        status = "insufficient_quality"
    else:
        status = "no_defect"
    base = full or answers[0]
    quality = base.image_quality if status != "insufficient_quality" else next(
        a.image_quality for a in answers if a.status == "insufficient_quality")
    uncertainty = max((a.overall_uncertainty for a in answers), key=LEVEL_RANK.__getitem__)
    summaries = [a.summary_fr for a in answers if a.summary_fr]
    return ModelAnswer(status=status, defects=defects if status == "defects_found" else [],
                       image_quality=quality, overall_uncertainty=uncertainty,
                       needs_human_review=any(a.needs_human_review for a in answers) or status == "needs_review",
                       regions_to_inspect=[], summary_fr=" ".join(summaries)[:600])


def adaptive_tiles(full: ModelAnswer, limit: int = 2) -> list[Tile]:
    """Tiles worth a second look after the full pass (never more than ``limit``).

    Triggered by regions the model asked to inspect, by defects with high
    uncertainty. Without any located region nothing is added (no extra
    request): a ``needs_review`` without region stays for the human reviewer.
    """
    if full.status == "insufficient_quality":
        return []
    regions = list(full.regions_to_inspect)
    regions += [d.bbox for d in full.defects if d.uncertainty == "high" and d.bbox]
    grid = tiles()
    if not regions:
        return []
    scored = sorted(grid, key=lambda t: -sum(t.contains_region(r) for r in regions))
    return [t for t in scored if any(t.contains_region(r) > 0.25 for r in regions)][:limit]
