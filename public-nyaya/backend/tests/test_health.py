"""Health/version endpoints (F0.2 verification)."""

from __future__ import annotations


def test_healthz_ok(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    # X-Request-Id middleware must stamp every response
    assert resp.headers.get("X-Request-Id")


def test_request_id_passthrough(client):
    resp = client.get("/healthz", headers={"X-Request-Id": "req-abc"})
    assert resp.headers.get("X-Request-Id") == "req-abc"


def test_version(client):
    resp = client.get("/api/v1/version")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "nyaya-api"
    assert body["version"] == "0.1.0"
    assert body["env"] == "development"


def test_readyz_degraded_without_dependencies(client):
    """No local MySQL/Redis in unit env -> 503 degraded with per-dep errors."""
    resp = client.get("/readyz")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["checks"]["mysql"].startswith("error:")
    assert body["checks"]["redis"].startswith("error:")


def test_metrics_disabled_returns_404(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "metrics_enabled", False)
    assert client.get("/metrics").status_code == 404
