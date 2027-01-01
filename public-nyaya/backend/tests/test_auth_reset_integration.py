"""Integration: password reset + change on real MySQL 8.4 + Redis 7 (F1.5).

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
from redis import Redis
from sqlalchemy import create_engine, text
from testcontainers.community.redis import RedisContainer

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

TERMS = "2026.12.29-1"
PASSWORD = "correct-horse-battery"
NEW_PASSWORD = "brand-new-s3cret-pass"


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


def _register(client: TestClient, captured: list, email: str) -> None:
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


def _login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    match = re.search(r"nl_session=([0-9a-f]{64})", resp.headers.get("set-cookie", ""))
    assert match, resp.headers.get("set-cookie")
    return match.group(1)


def _request_reset(client: TestClient, email: str) -> None:
    resp = client.post("/api/v1/auth/password-reset", json={"email": email})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"sent": True}


def _last_reset_token(captured: list) -> str:
    msg = captured[-1]
    assert msg.tags == ("password_reset",), msg.tags
    match = re.search(r"token=([0-9a-f]{64})", msg.text)
    assert match, msg.text
    return match.group(1)


def _count_reset_rows(url: str, email: str) -> int:
    engine = create_engine(url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT COUNT(*) AS n FROM email_verifications ev "
                "JOIN users u ON u.id = ev.user_id "
                "WHERE u.email = :email AND ev.purpose = 'password_reset'"
            ),
            {"email": email},
        ).one()
    engine.dispose()
    return int(row.n)


def test_full_reset_flow(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "reset.flow@example.com"
    _register(client, captured, email)

    before = len(captured)
    _request_reset(client, email)
    assert len(captured) == before + 1
    token = _last_reset_token(captured)

    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"ok": True}

    # old password no longer works, new one does
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": NEW_PASSWORD}
    ).status_code == 200


def test_unknown_email_no_oracle(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    before = len(captured)
    _request_reset(client, "ghost.nobody@example.com")
    # identical response, no email, no token row
    assert len(captured) == before
    assert _count_reset_rows(mysql_url, "ghost.nobody@example.com") == 0


def test_wrong_token_rejected(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "reset.wrongtok@example.com"
    _register(client, captured, email)
    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "f" * 64, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_token_replay_rejected(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "reset.replay@example.com"
    _register(client, captured, email)
    _request_reset(client, email)
    token = _last_reset_token(captured)

    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token, "new_password": NEW_PASSWORD},
        ).status_code
        == 200
    )
    # second use of the same token: single-use, no oracle
    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "another-new-pass-9"},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_expired_token_rejected(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "reset.expired@example.com"
    _register(client, captured, email)
    _request_reset(client, email)
    token = _last_reset_token(captured)

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE email_verifications ev JOIN users u ON u.id = ev.user_id "
                "SET ev.expires_at = NOW(3) - INTERVAL 1 HOUR "
                "WHERE u.email = :email AND ev.purpose = 'password_reset'"
            ),
            {"email": email},
        )
        conn.commit()
    engine.dispose()

    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_confirm_kills_all_sessions(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "reset.killsessions@example.com"
    _register(client, captured, email)
    sid_a = _login(client, email)
    sid_b = _login(client, email)

    _request_reset(client, email)
    token = _last_reset_token(captured)
    assert (
        client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token, "new_password": NEW_PASSWORD},
        ).status_code
        == 200
    )

    # both sessions are dead (logout on a dead cookie -> 401)
    for sid in (sid_a, sid_b):
        resp = client.post("/api/v1/auth/logout", cookies={"nl_session": sid})
        assert resp.status_code == 401, resp.text
        assert resp.json()["error"]["code"] == "auth.invalid_session"

    # Redis cache entries flushed
    r = Redis.from_url(redis_url)
    assert r.exists(f"sess:{sid_a}", f"sess:{sid_b}") == 0


def test_change_password_happy(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "change.happy@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"ok": True}

    # current session survives (logout succeeds), old password dead, new works
    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid}).status_code == 200
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": NEW_PASSWORD}
    ).status_code == 200


def test_change_password_wrong_current(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "change.wrong@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "definitely-wrong", "new_password": NEW_PASSWORD},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.wrong_password"

    # session untouched, password unchanged
    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid}).status_code == 200
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    ).status_code == 200


def test_change_password_revokes_other_sessions_only(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "change.other@example.com"
    _register(client, captured, email)
    sid_a = _login(client, email)
    sid_b = _login(client, email)

    resp = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        cookies={"nl_session": sid_a},
    )
    assert resp.status_code == 200, resp.text

    # A survives, B is revoked (and its cache entry flushed)
    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid_a}).status_code == 200
    resp_b = client.post("/api/v1/auth/logout", cookies={"nl_session": sid_b})
    assert resp_b.status_code == 401
    assert resp_b.json()["error"]["code"] == "auth.invalid_session"
    r = Redis.from_url(redis_url)
    assert r.exists(f"sess:{sid_b}") == 0


def test_issuance_limit_3_per_hour(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "reset.limit@example.com"
    _register(client, captured, email)

    for _ in range(4):
        _request_reset(client, email)

    # always 200, but only 3 tokens were issued (4th suppressed by the counter)
    assert _count_reset_rows(mysql_url, email) == 3
    reset_emails = [m for m in captured if m.tags == ("password_reset",) and m.to == email]
    assert len(reset_emails) == 3
