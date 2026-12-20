"""The metrics endpoint is closed by default and never exposes identifiers."""

from pydantic import SecretStr

from app.config import settings

TOKEN = "metrics-token-for-tests-only-0123456789"


def test_closed_without_token(client, monkeypatch):
    monkeypatch.setattr(settings, "metrics_token", SecretStr(""))
    assert client.get("/metrics").status_code == 404


def test_requires_the_right_token(client, monkeypatch):
    monkeypatch.setattr(settings, "metrics_token", SecretStr(TOKEN))
    assert client.get("/metrics").status_code == 401
    wrong = {"Authorization": "Bearer wrong"}
    assert client.get("/metrics", headers=wrong).status_code == 401


def test_routes_are_templates(client, monkeypatch):
    monkeypatch.setattr(settings, "metrics_token", SecretStr(TOKEN))
    client.get("/api/health")
    client.get("/api/inspections/0f0f0f0f-private-identifier")
    good = {"Authorization": f"Bearer {TOKEN}"}
    text = client.get("/metrics", headers=good).text
    assert 'handler="/api/health"' in text
    assert "http_request_duration_seconds_bucket" in text
    assert "private-identifier" not in text
