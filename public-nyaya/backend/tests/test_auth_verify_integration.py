"""Integration: POST /auth/verify-email against real MySQL 8.4 (F1.3).

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

TERMS = "2026.12.29-1"


@pytest.fixture(scope="module")
def api_client(mysql_url):  # noqa: F811  (fixture import from test_db_integration)
    """TestClient wired to the container DB, with email capture."""
    os.environ["NYAYA_DATABASE_URL"] = mysql_url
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

    from app.main import create_app
    from app.services.email import DevEmailSender, EmailMessage, get_email_sender

    captured: list[EmailMessage] = []
    app = create_app()
    app.dependency_overrides[get_email_sender] = lambda: DevEmailSender(sink=captured)
    with TestClient(app) as client:
        yield client, captured


def _user_pk(conn, logical_code: str) -> int:
    return conn.execute(
        text("SELECT id FROM users WHERE logical_code = :lc"), {"lc": logical_code}
    ).scalar_one()


def _register(client: TestClient, captured: list, email: str) -> tuple[str, str]:
    """Register a fresh user; return (user_id, emailed token)."""
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-battery",
            "language": "en",
            "role": "citizen",
            "terms_version_accepted": TERMS,
            "consents": [{"purpose": "platform_terms", "granted": True}],
        },
    )
    assert resp.status_code == 201, resp.text
    user_id = resp.json()["data"]["user_id"]
    match = re.search(r"token=([0-9a-f]{64})", captured[-1].text)
    assert match, captured[-1].text
    return user_id, match.group(1)


def test_verify_email_happy_path(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    user_id, token = _register(client, captured, "verify.ok@example.com")

    resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"ok": True}

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        user = conn.execute(
            text("SELECT email_verified_at FROM users WHERE logical_code = :lc"),
            {"lc": user_id},
        ).one()
        assert user.email_verified_at is not None

        row = conn.execute(
            text("SELECT consumed_at, attempts FROM email_verifications WHERE user_id = :uid"),
            {"uid": _user_pk(conn, user_id)},
        ).one()
        assert row.consumed_at is not None
        assert row.attempts == 0

        audit = conn.execute(
            text(
                "SELECT action, target_kind FROM audit_logs "
                "WHERE action = 'auth.email_verified' AND target_id = :tid"
            ),
            {"tid": _user_pk(conn, user_id)},
        ).one()
        assert audit.target_kind == "user"

    engine.dispose()


def test_verify_email_reuse_rejected(api_client):
    client, captured = api_client
    _, token = _register(client, captured, "verify.reuse@example.com")
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_verify_email_wrong_token(api_client):
    client, captured = api_client
    _register(client, captured, "verify.wrong@example.com")
    resp = client.post("/api/v1/auth/verify-email", json={"token": "f" * 64})
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_verify_email_expired_token(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    user_id, token = _register(client, captured, "verify.expired@example.com")

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE email_verifications SET expires_at = NOW(3) - INTERVAL 1 MINUTE "
                "WHERE user_id = :uid"
            ),
            {"uid": _user_pk(conn, user_id)},
        )
        conn.commit()
    engine.dispose()

    resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT attempts, consumed_at FROM email_verifications WHERE user_id = :uid"),
            {"uid": _user_pk(conn, user_id)},
        ).one()
    engine.dispose()
    assert row.attempts == 1
    assert row.consumed_at is None  # one failure below the lock threshold


def test_verify_email_locks_after_five_failures(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    user_id, token = _register(client, captured, "verify.lock@example.com")

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE email_verifications SET expires_at = NOW(3) - INTERVAL 1 MINUTE "
                "WHERE user_id = :uid"
            ),
            {"uid": _user_pk(conn, user_id)},
        )
        conn.commit()
    engine.dispose()

    for _ in range(5):
        resp = client.post("/api/v1/auth/verify-email", json={"token": token})
        assert resp.status_code == 404

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT attempts, consumed_at FROM email_verifications WHERE user_id = :uid"),
            {"uid": _user_pk(conn, user_id)},
        ).one()
    engine.dispose()
    assert row.attempts == 5
    assert row.consumed_at is not None  # locked: further attempts are no-ops

    resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 404
