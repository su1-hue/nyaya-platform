"""Integration: POST /auth/register against real MySQL 8.4 (F1.2).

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
EMAIL = "priya.kumar@example.com"
PASSWORD = "correct-horse-battery"

PAYLOAD = {
    "email": EMAIL,
    "password": PASSWORD,
    "language": "ta",
    "role": "citizen",
    "terms_version_accepted": TERMS,
    "consents": [
        {"purpose": "platform_terms", "granted": True},
        {"purpose": "ai_processing", "granted": True},
    ],
}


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


def _token_from_email(captured: list) -> str:
    assert len(captured) == 1, [m.subject for m in captured]
    match = re.search(r"token=([0-9a-f]{64})", captured[0].text)
    assert match, captured[0].text
    return match.group(1)


def test_register_creates_full_record(api_client, mysql_url):  # noqa: F811
    client, captured = api_client

    resp = client.post("/api/v1/auth/register", json=PAYLOAD)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["error"] is None
    assert body["meta"]["request_id"]
    data = body["data"]
    assert re.fullmatch(r"USR-\d{6}", data["user_id"]), data
    assert data["email_verified"] is False
    assert data["verification_sent_at"].endswith("Z")
    user_id = data["user_id"]

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        user = conn.execute(
            text(
                "SELECT id, logical_code, email, role, locale, status, password_hash, "
                "email_verified_at FROM users WHERE logical_code = :lc"
            ),
            {"lc": user_id},
        ).one()
        assert user.id is not None
        assert user.email == EMAIL
        assert user.role == "citizen"
        assert user.locale == "ta"
        assert user.status == "active"
        assert user.email_verified_at is None
        assert user.password_hash.startswith("$argon2id$")

        profile = conn.execute(
            text("SELECT full_name, preferred_language FROM user_profiles WHERE user_id = :uid"),
            {"uid": user.id},
        ).one()
        assert profile.full_name == "Priya Kumar"
        assert profile.preferred_language == "ta"

        consents = conn.execute(
            text(
                "SELECT purpose, consented, terms_version, channel FROM user_consents "
                "WHERE user_id = :uid ORDER BY purpose"
            ),
            {"uid": user.id},
        ).all()
        # ENUM ORDER BY sorts by internal index, not string value
        assert [(c.purpose, c.consented) for c in consents] == [
            ("platform_terms", True),
            ("ai_processing", True),
        ]
        assert all(c.terms_version == TERMS for c in consents)
        assert all(c.channel == "checkbox" for c in consents)

        token_row = conn.execute(
            text(
                "SELECT purpose, token_hash, expires_at, consumed_at, attempts "
                "FROM email_verifications WHERE user_id = :uid"
            ),
            {"uid": user.id},
        ).one()
        assert token_row.purpose == "verify_email"
        assert re.fullmatch(r"[0-9a-f]{64}", token_row.token_hash)
        assert token_row.consumed_at is None
        assert token_row.attempts == 0
        delta = token_row.expires_at - conn.execute(text("SELECT NOW(3)")).scalar()
        assert 29 * 60 < delta.total_seconds() <= 30 * 60

        audit = conn.execute(
            text(
                "SELECT action, actor_type, actor_id, target_kind, target_id, actor_ip_hash "
                "FROM audit_logs WHERE action = 'auth.register'"
            )
        ).one()
        assert audit.actor_type == "user"
        assert audit.actor_id == user.id
        assert audit.target_kind == "user"
        assert audit.target_id == user.id
        assert re.fullmatch(r"[0-9a-f]{64}", audit.actor_ip_hash)

    engine.dispose()

    # The emailed token is stored only as its SHA-256 hash.
    import hashlib

    token = _token_from_email(captured)
    assert hashlib.sha256(token.encode()).hexdigest() == token_row.token_hash
    assert captured[0].to == EMAIL


def test_register_duplicate_email_returns_409(api_client):
    client, _ = api_client
    resp = client.post("/api/v1/auth/register", json=PAYLOAD)
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "auth.email_exists"


def test_register_outdated_terms_returns_422(api_client):
    client, _ = api_client
    payload = {**PAYLOAD, "email": "other@example.com", "terms_version_accepted": "2020.01.01-1"}
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "auth.terms_outdated"
    assert error["details"] == {"current_terms_version": TERMS}


def test_register_without_platform_terms_returns_422(api_client):
    client, _ = api_client
    payload = {
        **PAYLOAD,
        "email": "noconsent@example.com",
        "consents": [{"purpose": "ai_processing", "granted": True}],
    }
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "auth.consent_required"


def test_register_validation_errors_use_envelope(api_client):
    client, _ = api_client
    bad = {**PAYLOAD, "email": "not-an-email", "password": "short"}
    resp = client.post("/api/v1/auth/register", json=bad)
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert body["data"] is None
    assert body["error"]["code"] == "validation.error"
    assert isinstance(body["error"]["details"], list)
    assert body["meta"]["request_id"]


def test_register_lawyer_role(api_client, mysql_url):  # noqa: F811
    client, _ = api_client
    payload = {**PAYLOAD, "email": "advocate@example.com", "role": "lawyer"}
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201, resp.text

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT role, segment, locale FROM users WHERE email = :email"),
            {"email": "advocate@example.com"},
        ).one()
    engine.dispose()
    assert row.role == "lawyer"
    assert row.segment == "citizen"
    assert row.locale == "ta"
