"""Integration: audit log (F1.9) on real MySQL 8.4 + Redis 7.

Verifies the Phase 1 DoD: an audit row exists for every mutation,
states are PII-redacted on write, and the global guard writes a
fallback row for successful mutations that skipped auditing.

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from testcontainers.community.redis import RedisContainer

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

TERMS = "2026.12.29-1"
PASSWORD = "correct-horse-battery"
NEW_PASSWORD = "brand-new-pass-7"

# Test-only routes to exercise the audit guard (not part of the real API).
test_router = APIRouter()


@test_router.post("/test/unaudited")
def unaudited_mutation(fail: bool = False):
    if fail:
        from app.core.errors import AppError

        raise AppError(
            "test.forced_failure", "Forced failure for the audit guard test.", status_code=400
        )
    return {"ok": True}


@test_router.get("/test/unaudited-read")
def unaudited_read():
    return {"ok": True}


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
    app.include_router(test_router, prefix="/api/v1")
    app.dependency_overrides[get_email_sender] = lambda: DevEmailSender(sink=captured)
    with TestClient(app) as client:
        yield client, captured


# --- helpers --------------------------------------------------------------------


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


def _login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.cookies.get("nl_session") or ""


def _token_for(captured: list, email: str) -> str:
    msgs = [m for m in captured if m.to == email]
    assert msgs, f"no email captured for {email}"
    match = re.search(r"token=([0-9a-f]{64})", msgs[-1].text)
    assert match, msgs[-1].text
    return match.group(1)


def _user_id(url: str, email: str) -> int:
    engine = create_engine(url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id FROM users WHERE email = :email"), {"email": email}
        ).one()
    engine.dispose()
    return int(row.id)


def _audit_counts(url: str, user_id: int) -> Counter[str]:
    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT action FROM audit_logs WHERE actor_id = :uid"), {"uid": user_id}
        ).fetchall()
    engine.dispose()
    return Counter(r.action for r in rows)


def _fallback_rows(url: str, path: str) -> list[dict]:
    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT after_state FROM audit_logs"
                " WHERE action = 'unaudited.mutation'"
                " AND after_state->>'$.path' = :path"
            ),
            {"path": path},
        ).fetchall()
    engine.dispose()
    return [json.loads(r.after_state) for r in rows]


def _consent_rows(url: str, email: str, purpose: str) -> list[dict]:
    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT consented, withdrawn_at FROM user_consents"
                " WHERE user_id = (SELECT id FROM users WHERE email = :email)"
                " AND purpose = :purpose ORDER BY id"
            ),
            {"email": email, "purpose": purpose},
        ).fetchall()
    engine.dispose()
    return [dict(zip(("consented", "withdrawn_at"), r, strict=False)) for r in rows]


# --- tests -----------------------------------------------------------------------


def test_every_phase1_mutation_writes_audit_row(api_client, mysql_url):  # noqa: F811
    """Phase 1 DoD: audit rows present for every mutation."""
    client, captured = api_client
    email = "audit.journey@example.com"

    _register(client, captured, email)
    token = _token_for(captured, email)
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200

    sid = _login(client, email)
    resp = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "Audit Journey", "phone": "+919876543210", "language": "en"},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 200, resp.text

    # only platform_terms is granted at registration
    resp = client.post(
        "/api/v1/consents/platform_terms/withdraw", json={}, cookies={"nl_session": sid}
    )
    assert resp.status_code == 200, resp.text

    _login(client, email)  # a second live session
    sessions = client.get("/api/v1/users/me/sessions", cookies={"nl_session": sid}).json()["data"]
    other = next(s for s in sessions if s["id"] != sid)
    del_resp = client.delete(
        f"/api/v1/users/me/sessions/{other['id']}", cookies={"nl_session": sid}
    )
    assert del_resp.status_code == 200

    assert client.post("/api/v1/auth/password-reset", json={"email": email}).status_code == 200
    reset_token = _token_for(captured, email)
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_token, "new_password": NEW_PASSWORD},
        ).status_code
        == 200
    )

    sid3 = _login(client, email, NEW_PASSWORD)
    _login(client, email, NEW_PASSWORD)  # a second live session
    assert (
        client.post(
            "/api/v1/users/me/sessions/logout-all", cookies={"nl_session": sid3}
        ).status_code
        == 200
    )

    sid4 = _login(client, email, NEW_PASSWORD)
    assert (
        client.post(
            "/api/v1/auth/change-password",
            json={"current_password": NEW_PASSWORD, "new_password": PASSWORD},
            cookies={"nl_session": sid4},
        ).status_code
        == 200
    )
    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid4}).status_code == 200

    counts = _audit_counts(mysql_url, _user_id(mysql_url, email))
    expected = {
        "auth.register": 1,
        "auth.email_verified": 1,
        "auth.login": 5,
        "user.profile_updated": 1,
        "user.consent_withdrawn": 1,
        "user.session_revoked": 1,
        "user.sessions_revoked_all": 1,
        "auth.password_reset_requested": 1,
        "auth.password_reset": 1,
        "auth.password_changed": 1,
        "auth.logout": 1,
    }
    for action, n in expected.items():
        assert counts[action] == n, (action, counts)


def test_audit_redacts_pii_on_write(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "audit.redact@example.com"
    _register(client, captured, email)
    sid = _login(client, email)
    phone = "+919123456789"
    resp = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "Redacted Name", "phone": phone, "language": "ta"},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 200, resp.text

    uid = _user_id(mysql_url, email)
    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        prof = conn.execute(
            text(
                "SELECT before_state, after_state FROM audit_logs"
                " WHERE action = 'user.profile_updated' AND actor_id = :uid"
            ),
            {"uid": uid},
        ).one()
        reg = conn.execute(
            text(
                "SELECT after_state FROM audit_logs"
                " WHERE action = 'auth.register' AND actor_id = :uid"
            ),
            {"uid": uid},
        ).one()
    engine.dispose()

    before, after = json.loads(prof.before_state), json.loads(prof.after_state)
    assert before["phone"] is None  # fresh user had no phone yet
    assert after["phone"] == "***"
    blob = json.dumps([before, after])
    assert phone not in blob
    assert "9123456789" not in blob

    # flag keys survive redaction intact (bools, not PII)
    reg_after = json.loads(reg.after_state)
    assert reg_after["email_verified"] is False


def test_unaudited_mutation_gets_fallback_row(api_client, mysql_url):  # noqa: F811
    client, _ = api_client
    path = "/api/v1/test/unaudited"
    before = len(_fallback_rows(mysql_url, path))

    resp = client.post(path)
    assert resp.status_code == 200, resp.text
    rows = _fallback_rows(mysql_url, path)
    assert len(rows) == before + 1
    assert rows[-1] == {"method": "POST", "path": path, "status": 200}

    # reads never trigger the guard
    assert client.get("/api/v1/test/unaudited-read").status_code == 200
    assert len(_fallback_rows(mysql_url, path)) == before + 1


def test_failed_mutation_gets_no_fallback_row(api_client, mysql_url):  # noqa: F811
    client, _ = api_client
    path = "/api/v1/test/unaudited"
    before = len(_fallback_rows(mysql_url, path))

    resp = client.post(path, params={"fail": "true"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "test.forced_failure"
    assert len(_fallback_rows(mysql_url, path)) == before


def test_consent_rewithdraw_noop_writes_no_audit_row(api_client, mysql_url):  # noqa: F811
    """The idempotent re-withdrawal is an intentional no-op: no row, no
    audit, and no guard fallback either."""
    client, captured = api_client
    email = "audit.noop@example.com"
    _register(client, captured, email)
    sid = _login(client, email)
    path = "/api/v1/consents/platform_terms/withdraw"
    before = len(_fallback_rows(mysql_url, path))

    assert client.post(path, json={}, cookies={"nl_session": sid}).status_code == 200
    second = client.post(path, json={}, cookies={"nl_session": sid})
    assert second.status_code == 200, second.text
    assert second.json()["data"]["ok"] is True

    assert len(_fallback_rows(mysql_url, path)) == before
    rows = _consent_rows(mysql_url, email, "platform_terms")
    assert len(rows) == 2
    assert rows[0]["consented"] == 1 and rows[0]["withdrawn_at"] is None
    assert rows[1]["consented"] == 0 and rows[1]["withdrawn_at"] is not None
