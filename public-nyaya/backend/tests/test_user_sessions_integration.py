"""Integration: session management (GET/DELETE /users/me/sessions, logout-all)
on real MySQL 8.4 + Redis 7 (F1.6).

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


def test_list_sessions_shape_and_current_flag(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "sess.list@example.com"
    _register(client, captured, email)
    sid_a = _login(client, email)
    sid_b = _login(client, email)

    resp = client.get("/api/v1/users/me/sessions", cookies={"nl_session": sid_a})
    assert resp.status_code == 200, resp.text
    items = resp.json()["data"]
    assert {item["id"] for item in items} == {sid_a, sid_b}
    expected_keys = {"id", "device_hint", "ip_range", "created_at", "last_seen_at", "current"}
    for item in items:
        assert set(item) == expected_keys
        assert item["ip_range"] is None  # only a salted hash is stored (§22.4)
        assert item["device_hint"] in {"mobile", "tablet", "desktop", "unknown"}
    currents = [item for item in items if item["current"]]
    assert [item["id"] for item in currents] == [sid_a]


def test_list_sessions_requires_auth(api_client, mysql_url, redis_url):  # noqa: F811
    client, _, _ = api_client
    resp = client.get("/api/v1/users/me/sessions")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_kill_one_session(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "sess.kill@example.com"
    _register(client, captured, email)
    sid_a = _login(client, email)
    sid_b = _login(client, email)

    resp = client.delete(
        f"/api/v1/users/me/sessions/{sid_b}", cookies={"nl_session": sid_a}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"ok": True}

    # B is dead (and its cache flushed)
    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid_b}).status_code == 401
    r = Redis.from_url(redis_url)
    assert r.exists(f"sess:{sid_b}") == 0

    # A survives: the authenticated list works and shows only A
    resp = client.get("/api/v1/users/me/sessions", cookies={"nl_session": sid_a})
    assert resp.status_code == 200, resp.text
    items = resp.json()["data"]
    assert [item["id"] for item in items] == [sid_a]


def test_kill_foreign_session_is_404(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email_x = "sess.foreign.x@example.com"
    email_y = "sess.foreign.y@example.com"
    _register(client, captured, email_x)
    _register(client, captured, email_y)
    sid_x = _login(client, email_x)
    sid_y = _login(client, email_y)

    # Y cannot see or kill X's session: 404, not 403 (object-level, §22.3)
    resp = client.delete(f"/api/v1/users/me/sessions/{sid_x}", cookies={"nl_session": sid_y})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "user.session_not_found"

    # X's session is untouched
    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid_x}).status_code == 200


def test_kill_unknown_session_is_404(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "sess.unknown@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.delete(
        "/api/v1/users/me/sessions/" + "0" * 64, cookies={"nl_session": sid}
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "user.session_not_found"


def test_logout_all_kills_everything(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    email = "sess.all@example.com"
    _register(client, captured, email)
    sid_a = _login(client, email)
    sid_b = _login(client, email)

    resp = client.post("/api/v1/users/me/sessions/logout-all", cookies={"nl_session": sid_a})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {"ok": True}

    # both sessions dead, caches flushed, list unreachable
    for sid in (sid_a, sid_b):
        assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid}).status_code == 401
    r = Redis.from_url(redis_url)
    assert r.exists(f"sess:{sid_a}", f"sess:{sid_b}") == 0
    assert client.get("/api/v1/users/me/sessions", cookies={"nl_session": sid_a}).status_code == 401
