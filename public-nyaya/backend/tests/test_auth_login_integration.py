"""Integration: POST /auth/login + /auth/logout on real MySQL 8.4 + Redis 7 (F1.4).

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import timedelta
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

    get_settings.cache_clear()

    import app.db.session as session_mod

    session_mod._engine = None
    session_mod._session_factory = None

    from app.core.redis import reset_redis
    from app.main import create_app
    from app.services.email import DevEmailSender, EmailMessage, get_email_sender
    from app.services.lockout import reset_lockout_backend

    reset_redis()
    reset_lockout_backend()

    captured: list[EmailMessage] = []
    app = create_app()
    app.dependency_overrides[get_email_sender] = lambda: DevEmailSender(sink=captured)
    with TestClient(app) as client:
        yield client, captured, redis_url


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


def _login(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def _cookie_session_id(resp) -> str:
    set_cookie = resp.headers.get("set-cookie", "")
    match = re.search(r"nl_session=([0-9a-f]{64})", set_cookie)
    assert match, set_cookie
    return match.group(1)


def test_login_success_issues_session_cookie(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    user_id = _register(client, captured, "login.ok@example.com")

    resp = _login(client, "login.ok@example.com")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["error"] is None
    data = body["data"]
    assert data["session_cookie"] == "nl_session"
    assert data["user"] == {"id": user_id, "role": "citizen", "email_verified": False}

    set_cookie = resp.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=lax" in set_cookie
    assert "Path=/" in set_cookie
    session_id = _cookie_session_id(resp)

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT user_id, ip_hash, device_label, created_at, last_seen_at, "
                "expires_at, revoked_at FROM user_sessions WHERE session_id = :sid"
            ),
            {"sid": session_id},
        ).one()
        assert row.ip_hash is not None
        assert row.device_label is not None
        assert row.revoked_at is None
        delta = row.expires_at - row.created_at
        assert timedelta(days=29) < delta <= timedelta(days=30)

        login_at = conn.execute(
            text("SELECT last_login_at FROM users WHERE logical_code = :lc"),
            {"lc": user_id},
        ).scalar_one()
        assert login_at is not None

        audit = conn.execute(
            text(
                "SELECT action, target_kind FROM audit_logs "
                "WHERE action = 'auth.login' AND target_id = "
                "(SELECT id FROM users WHERE logical_code = :lc)"
            ),
            {"lc": user_id},
        ).one()
        assert audit.target_kind == "user"

    engine.dispose()

    r = Redis.from_url(redis_url, decode_responses=True)
    assert r.get(f"sess:{session_id}") is not None  # cache primed


def test_login_wrong_password_returns_401(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    user_id = _register(client, captured, "login.bad@example.com")

    resp = _login(client, "login.bad@example.com", password="wrong-password-1")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_credentials"

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        count = conn.execute(
            text(
                "SELECT COUNT(*) FROM user_sessions WHERE user_id = "
                "(SELECT id FROM users WHERE logical_code = :lc)"
            ),
            {"lc": user_id},
        ).scalar_one()
    engine.dispose()
    assert count == 0  # no session on failed login


def test_login_unknown_email_same_error_code(api_client):
    client, _, _ = api_client
    resp = _login(client, "ghost.nobody@example.com")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_credentials"


def test_login_lockout_after_five_failures(api_client):
    client, captured, _ = api_client
    _register(client, captured, "login.lock@example.com")

    for _ in range(5):
        resp = _login(client, "login.lock@example.com", password="wrong-password-1")
        assert resp.status_code == 401, resp.text

    # even the correct password is refused while locked
    resp = _login(client, "login.lock@example.com")
    assert resp.status_code == 423, resp.text
    assert resp.json()["error"]["code"] == "auth.locked"


def test_logout_revokes_session(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    _register(client, captured, "login.out@example.com")
    resp = _login(client, "login.out@example.com")
    session_id = _cookie_session_id(resp)

    resp = client.post(
        "/api/v1/auth/logout", cookies={"nl_session": session_id}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"ok": True}

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        revoked_at = conn.execute(
            text("SELECT revoked_at FROM user_sessions WHERE session_id = :sid"),
            {"sid": session_id},
        ).scalar_one()
    engine.dispose()
    assert revoked_at is not None

    r = Redis.from_url(redis_url, decode_responses=True)
    assert r.get(f"sess:{session_id}") is None  # cache evicted

    # the dead cookie no longer authenticates
    resp = client.post("/api/v1/auth/logout", cookies={"nl_session": session_id})
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_logout_without_cookie_returns_401(api_client):
    client, _, _ = api_client
    resp = client.post("/api/v1/auth/logout")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_session_sliding_touch_extends_expiry(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    _register(client, captured, "login.slide@example.com")
    resp = _login(client, "login.slide@example.com")
    session_id = _cookie_session_id(resp)

    # age the session (MySQL + cold cache) and shrink its expiry window
    r = Redis.from_url(redis_url, decode_responses=True)
    r.delete(f"sess:{session_id}")
    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE user_sessions SET last_seen_at = NOW(3) - INTERVAL 2 MINUTE, "
                "expires_at = NOW(3) + INTERVAL 25 DAY WHERE session_id = :sid"
            ),
            {"sid": session_id},
        )
        conn.commit()
    engine.dispose()

    from app.db.session import get_session_factory
    from app.services.sessions import resolve_session, touch_session

    with get_session_factory()() as db:
        info = resolve_session(db, session_id)
        assert info is not None
        touch_session(db, info)

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        expires_at = conn.execute(
            text("SELECT expires_at FROM user_sessions WHERE session_id = :sid"),
            {"sid": session_id},
        ).scalar_one()
        now = conn.execute(text("SELECT NOW(3)")).scalar_one()
    engine.dispose()
    assert expires_at > now + timedelta(days=26)  # slid back to the full 30-day window


def test_admin_session_uses_twelve_hour_ttl(api_client, mysql_url):  # noqa: F811
    client, _, _ = api_client

    from app.services.password import hash_password

    engine = create_engine(mysql_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (logical_code, email, password_hash, role, segment, "
                "status, locale) VALUES (:lc, :email, :ph, 'admin', 'citizen', 'active', 'en')"
            ),
            {"lc": "USR-900001", "email": "admin.ttl@example.com", "ph": hash_password(PASSWORD)},
        )
    engine.dispose()

    resp = _login(client, "admin.ttl@example.com")
    assert resp.status_code == 200, resp.text
    session_id = _cookie_session_id(resp)

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT created_at, expires_at FROM user_sessions WHERE session_id = :sid"
            ),
            {"sid": session_id},
        ).one()
    engine.dispose()
    delta = row.expires_at - row.created_at
    assert timedelta(hours=11) < delta <= timedelta(hours=12)
