"""Integration: consent ledger (GET /consents, POST /consents/{purpose}/withdraw)
on real MySQL 8.4 + Redis 7 (F1.8).

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import create_engine, text
from testcontainers.community.redis import RedisContainer

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

TERMS = "2026.12.29-1"
PASSWORD = "correct-horse-battery"
SWEEP_TASK = "app.workers.tasks.sweep.consent_sweep"


@pytest.fixture(scope="module")
def redis_url():
    with RedisContainer("redis:7") as container:
        yield f"redis://localhost:{container.get_exposed_port(6379)}"


@pytest.fixture(scope="module")
def api_client(mysql_url, redis_url):  # noqa: F811  (fixture import from test_db_integration)
    """TestClient wired to the container MySQL + Redis, with email capture."""
    os.environ["NYAYA_DATABASE_URL"] = mysql_url
    os.environ["NYAYA_REDIS_URL"] = redis_url
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr

    from app.core.config import get_settings
    from app.core.redis import reset_redis
    from app.main import create_app
    from app.services.email import DevEmailSender, get_email_sender
    from app.services.lockout import reset_lockout_backend

    get_settings.cache_clear()
    import app.db.session as session_mod

    session_mod._engine = None
    session_mod._session_factory = None
    reset_redis()
    reset_lockout_backend()

    captured: list = []
    app = create_app()
    app.dependency_overrides[get_email_sender] = lambda: DevEmailSender(sink=captured)
    with TestClient(app) as client:
        yield client, captured


def _register(client: TestClient, captured: list, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "language": "en",
            "role": "citizen",
            "terms_version_accepted": TERMS,
            "consents": [{"purpose": "platform_terms", "granted": True}],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["user_id"]


def _login(client: TestClient, email: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.cookies.get("nl_session") or ""


def _user_id(url: str, email: str) -> int:
    engine = create_engine(url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id FROM users WHERE email = :email"), {"email": email}
        ).one()
    engine.dispose()
    return int(row.id)


def _consent_rows(url: str, email: str, purpose: str) -> list[dict]:
    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT uc.id, uc.consented, uc.terms_version, uc.consented_at, uc.withdrawn_at "
                "FROM user_consents uc JOIN users u ON u.id = uc.user_id "
                "WHERE u.email = :email AND uc.purpose = :purpose ORDER BY uc.id"
            ),
            {"email": email, "purpose": purpose},
        ).all()
    engine.dispose()
    return [dict(row._mapping) for row in rows]


def _sweep_messages(redis_url: str) -> list[dict]:
    """Celery messages on the default queue (kombu redis envelope format)."""
    import base64

    r = Redis.from_url(redis_url)
    msgs = []
    for raw in r.lrange("default", 0, -1):
        envelope = json.loads(raw)
        headers = envelope.get("headers") or {}
        if headers.get("task") != SWEEP_TASK:
            continue
        body = json.loads(base64.b64decode(envelope["body"]))
        args, kwargs = body[0], body[1]
        msgs.append({"task": headers["task"], "args": args, "kwargs": kwargs})
    return msgs


# --- GET /consents -----------------------------------------------------------


def test_list_consents_requires_auth(api_client):
    client, _ = api_client
    resp = client.get("/api/v1/consents")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_list_consents_shape(api_client):
    client, captured = api_client
    email = "consent.list@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.get("/api/v1/consents", cookies={"nl_session": sid})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["error"] is None
    entries = body["data"]
    assert len(entries) == 1
    entry = entries[0]
    expected_keys = {"purpose", "granted", "version", "granted_at", "withdrawn_at", "audit_ref"}
    assert set(entry) == expected_keys
    assert entry["purpose"] == "platform_terms"
    assert entry["granted"] is True
    assert entry["version"] == TERMS
    assert entry["granted_at"] is not None
    assert entry["withdrawn_at"] is None
    assert entry["audit_ref"] is None  # grant happened at registration


# --- POST /consents/{purpose}/withdraw ----------------------------------------


def test_withdraw_unknown_purpose(api_client):
    client, captured = api_client
    email = "consent.bogus@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.post("/api/v1/consents/bogus/withdraw", json={}, cookies={"nl_session": sid})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "consent.unknown_purpose"


def test_withdraw_no_prior_consent(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "consent.never@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    # ai_processing was never granted at registration -> nothing to withdraw
    resp = client.post(
        "/api/v1/consents/ai_processing/withdraw", json={}, cookies={"nl_session": sid}
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "consent.unknown_purpose"
    assert _consent_rows(mysql_url, email, "ai_processing") == []


def test_withdraw_platform_terms_append_only(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured = api_client
    email = "consent.withdraw@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    before = len(_sweep_messages(redis_url))
    resp = client.post(
        "/api/v1/consents/platform_terms/withdraw",
        json={"reason": "no longer agree"},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["error"] is None
    assert body["data"]["ok"] is True
    assert "suspended" in body["data"]["effect"]

    # append-only: original row untouched, new row records the withdrawal
    rows = _consent_rows(mysql_url, email, "platform_terms")
    assert len(rows) == 2
    original, withdrawal = rows
    assert original["consented"] == 1
    assert original["withdrawn_at"] is None
    assert withdrawal["consented"] == 0
    assert withdrawal["withdrawn_at"] is not None
    assert withdrawal["terms_version"] == TERMS

    # ledger now shows withdrawn + audit reference
    entry = client.get("/api/v1/consents", cookies={"nl_session": sid}).json()["data"][0]
    assert entry["granted"] is False
    assert entry["withdrawn_at"] is not None
    assert entry["audit_ref"] is not None

    # the sweep job was enqueued on the default queue with the right args
    msgs = _sweep_messages(redis_url)
    assert len(msgs) == before + 1
    expected_kwargs = {"user_id": _user_id(mysql_url, email), "purpose": "platform_terms"}
    assert msgs[-1]["kwargs"] == expected_kwargs


def test_withdraw_idempotent(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "consent.twice@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    first = client.post(
        "/api/v1/consents/platform_terms/withdraw", json={}, cookies={"nl_session": sid}
    )
    assert first.status_code == 200, first.text

    second = client.post(
        "/api/v1/consents/platform_terms/withdraw", json={}, cookies={"nl_session": sid}
    )
    assert second.status_code == 200, second.text
    assert second.json()["data"]["ok"] is True

    # still exactly two rows — the no-op did not append a third
    assert len(_consent_rows(mysql_url, email, "platform_terms")) == 2
