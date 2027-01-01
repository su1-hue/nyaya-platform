"""Integration: profile CRUD (GET /users/me, PUT /users/me/profile) on real
MySQL 8.4 + Redis 7 (F1.7).

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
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


def _state_city_pair(url: str) -> tuple[int, int]:
    """A real (state_id, city_id) pair from the seeded gazetteer."""
    engine = create_engine(url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT s.id AS state_id, c.id AS city_id FROM cities c "
                "JOIN districts d ON d.id = c.district_id "
                "JOIN states s ON s.id = d.state_id LIMIT 1"
            )
        ).one()
    engine.dispose()
    return int(row.state_id), int(row.city_id)


def _other_state_id(url: str, exclude: int) -> int:
    engine = create_engine(url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id FROM states WHERE id != :x ORDER BY id LIMIT 1"),
            {"x": exclude},
        ).one()
    engine.dispose()
    return int(row.id)


# --- GET /users/me -----------------------------------------------------------


def test_get_me_requires_auth(api_client):
    client, _ = api_client
    resp = client.get("/api/v1/users/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_get_me_shape(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.me@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.get("/api/v1/users/me", cookies={"nl_session": sid})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["error"] is None
    data = body["data"]
    assert set(data) == {"user", "profile", "consents"}

    user = data["user"]
    assert user["id"].startswith("USR-")
    assert user["email"] == email
    assert user["email_verified"] is False
    assert user["role"] == "citizen"
    assert user["mfa_enabled"] is False

    profile = data["profile"]
    assert profile["full_name"] == "Profile Me"  # derived from the email local part
    assert profile["preferred_language"] == "en"
    assert profile["home_state_id"] is None
    assert profile["home_city_id"] is None

    purposes = {c["purpose"]: c for c in data["consents"]}
    assert "platform_terms" in purposes
    assert purposes["platform_terms"]["granted"] is True
    assert purposes["platform_terms"]["version"] == TERMS
    assert purposes["platform_terms"]["withdrawn_at"] is None


# --- PUT /users/me/profile ---------------------------------------------------


def test_update_profile_happy(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.edit@example.com"
    _register(client, captured, email)
    sid = _login(client, email)
    state_id, city_id = _state_city_pair(mysql_url)

    payload = {
        "display_name": "Meena Raman",
        "phone": "+919840012345",
        "language": "ta",
        "home_state_id": state_id,
        "home_city_id": city_id,
    }
    resp = client.put("/api/v1/users/me/profile", json=payload, cookies={"nl_session": sid})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["error"] is None
    profile = body["data"]["profile"]
    assert profile["full_name"] == "Meena Raman"
    assert profile["phone"] == "+919840012345"
    assert profile["preferred_language"] == "ta"
    assert profile["home_state_id"] == state_id
    assert profile["home_city_id"] == city_id

    # reflected in the next GET
    me = client.get("/api/v1/users/me", cookies={"nl_session": sid}).json()["data"]
    assert me["profile"]["full_name"] == "Meena Raman"
    assert me["profile"]["home_city_id"] == city_id


def test_update_profile_unknown_state(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.badstate@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "X", "language": "en", "home_state_id": 999999},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "user.unknown_location"


def test_update_profile_unknown_city(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.badcity@example.com"
    _register(client, captured, email)
    sid = _login(client, email)
    state_id, _ = _state_city_pair(mysql_url)

    resp = client.put(
        "/api/v1/users/me/profile",
        json={
            "display_name": "X",
            "language": "en",
            "home_state_id": state_id,
            "home_city_id": 999999,
        },
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "user.unknown_location"


def test_update_profile_city_state_mismatch(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.mismatch@example.com"
    _register(client, captured, email)
    sid = _login(client, email)
    state_id, city_id = _state_city_pair(mysql_url)
    other_state = _other_state_id(mysql_url, state_id)

    resp = client.put(
        "/api/v1/users/me/profile",
        json={
            "display_name": "X",
            "language": "en",
            "home_state_id": other_state,
            "home_city_id": city_id,  # belongs to a different state
        },
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "user.unknown_location"


def test_update_profile_phone_validation(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.phone@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    # malformed phone -> 422 validation.error
    resp = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "X", "phone": "12345", "language": "en"},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation.error"

    # valid E.164 is accepted
    resp = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "X", "phone": "+919840012345", "language": "en"},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["profile"]["phone"] == "+919840012345"


def test_update_profile_rejects_bad_language(api_client, mysql_url):  # noqa: F811
    client, captured = api_client
    email = "profile.lang@example.com"
    _register(client, captured, email)
    sid = _login(client, email)

    resp = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "X", "language": "xx"},
        cookies={"nl_session": sid},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation.error"
