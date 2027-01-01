"""Integration: rate limiting (F1.10) on real MySQL 8.4 + Redis 7.

Exhausts the auth window (10/min/IP+email) and the general window
(300/min, lowered per test via the settings object) and verifies the
429 `rate_limited` envelope + Retry-After header.

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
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
    os.environ.pop("NYAYA_GENERAL_RATE_LIMIT_PER_MIN", None)
    os.environ.pop("NYAYA_AUTH_RATE_LIMIT_PER_MIN", None)

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        check=True,
        capture_output=True,
    )

    from app.core.config import get_settings
    from app.core.redis import reset_redis
    from app.db import session as session_mod
    from app.main import create_app
    from app.services import email as email_mod
    from app.services import lockout as lockout_mod

    get_settings.cache_clear()
    session_mod._engine = None
    session_mod._session_factory = None
    reset_redis()
    lockout_mod.reset_lockout_backend()

    captured: list = []
    app = create_app()
    app.dependency_overrides[email_mod.get_email_sender] = lambda: email_mod.DevEmailSender(
        sink=captured
    )
    with TestClient(app) as client:
        yield client, captured


@pytest.fixture(autouse=True)
def _clean_rate_limit_counters():
    """Reset the ``rl:*`` counters before each test.

    All requests come from the same TestClient host, so the unauthenticated
    general-limiter key (``ip:<host>``) would otherwise carry over between
    tests within the same one-minute window.
    """
    from app.core.redis import get_redis

    r = get_redis()
    if r is not None:
        for key in r.scan_iter("rl:*"):
            r.delete(key)
    yield


def _register(client: TestClient, captured: list, email: str) -> int:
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


def test_auth_limiter_exhausts_to_429(api_client):
    """10 register attempts (IP+email window) pass; the 11th is 429."""
    client, captured = api_client
    email = "rl.auth@example.com"

    codes = [
        client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": PASSWORD,
                "language": "en",
                "role": "citizen",
                "terms_version_accepted": TERMS,
                "consents": [{"purpose": "platform_terms", "granted": True}],
            },
        ).status_code
        for _ in range(10)
    ]
    assert codes[0] == 201
    assert codes[1:] == [409] * 9  # duplicate email, but the window still counts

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
    assert resp.status_code == 429, resp.text
    assert resp.json()["error"]["code"] == "rate_limited"
    assert resp.json()["data"] is None
    assert int(resp.headers["Retry-After"]) >= 1


def test_general_limiter_exhausts_to_429(api_client):
    """An authenticated user hits the (lowered) general window on the 6th call."""
    client, captured = api_client
    from app.core.config import get_settings

    settings = get_settings()
    original = settings.general_rate_limit_per_min
    settings.general_rate_limit_per_min = 5
    try:
        email = "rl.general@example.com"
        _register(client, captured, email)  # unauthenticated: counts on the ip key
        sid = _login(client, email)  # unauthenticated: counts on the ip key

        for _ in range(5):
            resp = client.get("/api/v1/users/me", cookies={"nl_session": sid})
            assert resp.status_code == 200, resp.text

        resp = client.get("/api/v1/users/me", cookies={"nl_session": sid})
        assert resp.status_code == 429, resp.text
        assert resp.json()["error"]["code"] == "rate_limited"
        assert int(resp.headers["Retry-After"]) >= 1
    finally:
        settings.general_rate_limit_per_min = original


def test_non_api_paths_are_not_limited(api_client):
    """/healthz and /docs stay reachable even with an exhausted /api/v1 window."""
    client, captured = api_client
    from app.core.config import get_settings

    settings = get_settings()
    original = settings.general_rate_limit_per_min
    settings.general_rate_limit_per_min = 2
    try:
        email = "rl.nonapi@example.com"
        _register(client, captured, email)  # ip key: 1
        sid = _login(client, email)  # ip key: 2 -> window now full for the ip key

        # authenticated key is separate; exhaust it
        assert client.get("/api/v1/users/me", cookies={"nl_session": sid}).status_code == 200
        assert client.get("/api/v1/users/me", cookies={"nl_session": sid}).status_code == 200
        assert client.get("/api/v1/users/me", cookies={"nl_session": sid}).status_code == 429

        # non-/api/v1 paths are outside the limiter entirely
        assert client.get("/healthz").status_code == 200
        assert client.get("/docs").status_code == 200
    finally:
        settings.general_rate_limit_per_min = original
