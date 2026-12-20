"""Unit tests of the API: the model is replaced, as in the reference TP."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr, ValidationError

from app import main
from app.config import Settings
from app.detector import Detection


class FakeDetector:
    classes = ["crack", "leakage"]
    info = {"name": "residia-yolo11", "version": "7", "dataset_version": "abc"}

    def predict(self, image, confidence):
        found = Detection(0, "crack", 0.9, [1.0, 2.0, 30.0, 40.0])
        return ([found] if confidence <= 0.9 else []), 0.012


def photo(kind="JPEG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), "gray").save(buffer, kind)
    return buffer.getvalue()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "get_detector", FakeDetector)
    return TestClient(main.app)


def post(client, content, **kwargs):
    return client.post("/predict", files={"file": ("a.jpg", content)}, **kwargs)


def test_home(client):
    assert client.get("/").status_code == 200


def test_health_up(client):
    assert client.get("/health").json() == {"status": "UP", "model_version": "7"}


def test_health_down_without_model(monkeypatch):
    def missing():
        raise FileNotFoundError

    monkeypatch.setattr(main, "get_detector", missing)
    assert TestClient(main.app).get("/health").status_code == 503


def test_model_info(client):
    assert client.get("/model").json()["version"] == "7"


def test_prediction(client):
    response = post(client, photo())
    assert response.status_code == 200
    body = response.json()
    assert body["detections"][0]["label"] == "crack"
    assert body["detections"][0]["box"] == [1.0, 2.0, 30.0, 40.0]
    assert (body["model_version"], body["inference_ms"]) == ("7", 12.0)
    assert (body["image_width"], body["image_height"]) == (64, 48)


def test_confidence_is_forwarded(client):
    response = post(client, photo("PNG"), params={"confidence": 0.95})
    assert response.json()["detections"] == []


def test_missing_file(client):
    assert client.post("/predict").status_code == 422


@pytest.mark.parametrize("content", [b"", b"not an image", photo()[:80]])
def test_invalid_image(client, content):
    assert post(client, content).status_code == 422


def test_unexpected_format_is_refused(client):
    assert post(client, photo("BMP")).status_code == 422


def test_too_large(client, monkeypatch):
    monkeypatch.setattr(main.settings, "max_upload_mb", 0)
    assert post(client, photo()).status_code == 413


def test_decompression_bomb(client, monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    assert post(client, photo()).status_code == 422


def test_inference_error_is_counted(client, monkeypatch):
    def broken(self, image, confidence):
        raise RuntimeError("boom")

    monkeypatch.setattr(FakeDetector, "predict", broken)
    assert post(client, photo()).status_code == 500
    expected = 'residia_prediction_errors_total{reason="inference"}'
    assert expected in client.get("/metrics").text


def test_metrics(client):
    post(client, photo())
    text = client.get("/metrics").text
    assert 'residia_detections_total{classe="crack"}' in text
    assert "http_request_duration_seconds_bucket" in text


def test_api_key(client, monkeypatch):
    monkeypatch.setattr(main.settings, "inference_api_key", SecretStr("k" * 32))
    assert post(client, photo()).status_code == 401
    good = {"X-API-Key": "k" * 32}
    assert post(client, photo(), headers=good).status_code == 200


def test_metrics_token(client, monkeypatch):
    monkeypatch.setattr(main.settings, "metrics_token", SecretStr("m" * 32))
    assert client.get("/metrics").status_code == 401
    good = {"Authorization": "Bearer " + "m" * 32}
    assert client.get("/metrics", headers=good).status_code == 200


def test_production_requires_secrets():
    with pytest.raises(ValidationError):
        Settings(environment="production")
