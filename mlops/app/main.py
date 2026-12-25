"""Residia inference API: YOLO11 facade defect detection."""

from __future__ import annotations

import io
import secrets
import warnings
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from PIL import Image, UnidentifiedImageError
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_fastapi_instrumentator import Instrumentator
from prometheus_fastapi_instrumentator import metrics as http_metrics
from pydantic import BaseModel

from app.config import settings
from app.detector import Detector

Image.MAX_IMAGE_PIXELS = settings.max_image_pixels

app = FastAPI(
    title="Residia Inference API",
    version="1.0.0",
    description=(
        "Detection of facade defects (crack, leakage, abscission, corrosion, bulge) "
        "with YOLO11. The model is validated on simulated photos only: its output is "
        "a proposal, never a final diagnosis."
    ),
)
LATENCY_BUCKETS = (0.025, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1, 2, 5, 10)
Instrumentator(should_group_status_codes=False).add(
    http_metrics.default(latency_lowr_buckets=LATENCY_BUCKETS)
).instrument(app)

PREDICTIONS = Counter("residia_predictions_total", "Images analysed successfully")
DETECTIONS = Counter("residia_detections_total", "Defects detected", ["classe"])
ERRORS = Counter("residia_prediction_errors_total", "Failed predictions", ["reason"])
INFERENCE = Histogram(
    "residia_inference_seconds", "Model execution time", buckets=LATENCY_BUCKETS
)
MODEL_INFO = Gauge(
    "residia_model_info", "Model being served", ["version", "dataset_version"]
)

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer = HTTPBearer(auto_error=False)


class DetectionOut(BaseModel):
    class_id: int
    label: str
    confidence: float
    box: list[float]


class PredictionOut(BaseModel):
    model_name: str
    model_version: str
    image_width: int
    image_height: int
    inference_ms: float
    detections: list[DetectionOut]


@lru_cache
def get_detector() -> Detector:
    """Load the validated model once."""
    detector = Detector(
        settings.model_dir, settings.sessions, settings.threads_per_session
    )
    MODEL_INFO.labels(detector.info["version"], detector.info["dataset_version"]).set(1)
    for label in detector.classes:
        DETECTIONS.labels(classe=label)
    return detector


def same_secret(given: str, expected: str) -> bool:
    """Constant-time comparison; an unset secret disables the check (development)."""
    return not expected or secrets.compare_digest(given.encode(), expected.encode())


def require_api_key(key: Annotated[str | None, Depends(api_key_header)]) -> None:
    if not same_secret(key or "", settings.inference_api_key.get_secret_value()):
        raise HTTPException(401, "Missing or invalid API key")


def require_metrics_token(
    token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> None:
    given = token.credentials if token else ""
    if not same_secret(given, settings.metrics_token.get_secret_value()):
        raise HTTPException(401, "Missing or invalid metrics token")


def refuse(status: int, reason: str, message: str) -> HTTPException:
    """Count a failed prediction and build the HTTP error."""
    ERRORS.labels(reason=reason).inc()
    return HTTPException(status, message)


def read_image(content: bytes) -> Image.Image:
    """Decode an untrusted upload: JPEG or PNG only, bounded size."""
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise refuse(413, "too_large", "Image too large")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(content), formats=["JPEG", "PNG"])
            return image.convert("RGB")
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise refuse(422, "invalid_image", "JPEG or PNG image expected") from error


@app.get("/", tags=["Service"])
def home() -> dict:
    return {"message": "Residia Inference API", "docs": "/docs"}


@app.get("/health", tags=["Service"])
def health() -> dict:
    """UP only if the model is really loaded."""
    try:
        detector = get_detector()
    except Exception as error:
        raise HTTPException(503, "Model unavailable") from error
    return {"status": "UP", "model_version": detector.info["version"]}


@app.get("/model", tags=["Model"])
def model() -> dict:
    """Version, hashes, classes and measured performance of the served model."""
    return get_detector().info


@app.post("/predict", tags=["Model"], dependencies=[Depends(require_api_key)])
def predict(
    file: Annotated[UploadFile, File(description="Facade photo, JPEG or PNG")],
    confidence: Annotated[float, Query(ge=0.05, le=1)] = settings.default_confidence,
) -> PredictionOut:
    image = read_image(file.file.read(settings.max_upload_mb * 1024 * 1024 + 1))
    try:
        detector = get_detector()
        detections, elapsed = detector.predict(image, confidence)
    except Exception as error:
        raise refuse(500, "inference", "Prediction failed") from error
    PREDICTIONS.inc()
    INFERENCE.observe(elapsed)
    for detection in detections:
        DETECTIONS.labels(classe=detection.label).inc()
    return PredictionOut(
        model_name=detector.info["name"],
        model_version=detector.info["version"],
        image_width=image.width,
        image_height=image.height,
        inference_ms=round(elapsed * 1000, 2),
        detections=[DetectionOut(**vars(d)) for d in detections],

        #test
    )


@app.get("/metrics", tags=["Service"], dependencies=[Depends(require_metrics_token)])
def metrics() -> Response:
    """Prometheus metrics, protected by a bearer token."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
