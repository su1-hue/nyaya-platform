"""Integration: drive OAuth flow (F2.2) — mock Google, real MySQL 8.4 + Redis 7.

Covers the full §9.1 flow against a MockTransport Google:
- connect: pending row, state in Redis (``dr:state:*``, G-14), authorize URL
- callback: code exchange, scope assertion, id_token validation, envelope
  encryption, activation, audit, bootstrap enqueue, 302
- negatives: unknown/reused/missing state, scope creep, bad code, dup connect
- reconnect adopts the existing row (§9.9)
- accounts listing with root_folder_ready

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx import MockTransport
from redis import Redis
from sqlalchemy import create_engine, text
from testcontainers.community.redis import RedisContainer

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

TERMS = "2026.12.29-1"
PASSWORD = "correct-horse-battery"
KEK_B64 = base64.b64encode(os.urandom(32)).decode()

REFRESH_TOKEN = "1//ref-integration-secret"
GOOGLE_SUBJECT = "google-sub-777"
ACCOUNT_EMAIL = "priya.drive@gmail.com"
BOOTSTRAP_TASK = "app.workers.tasks.sync.drive_bootstrap_tree"


def _jwt(claims: dict) -> str:
    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    header = b64(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = b64(json.dumps(claims).encode())
    return f"{header}.{payload}.c2ln"


def _mock_google_handler(request: httpx.Request) -> httpx.Response:
    """Mock Google: /token (code exchange) + /userinfo."""
    if request.url.path == "/token":
        form = dict(parse_qsl(request.read().decode()))
        code = form.get("code", "")
        if code == "good-code":
            now = int(time.time())
            return httpx.Response(
                200,
                json={
                    "access_token": "at-123",
                    "refresh_token": REFRESH_TOKEN,
                    "expires_in": 3599,
                    "scope": "openid https://www.googleapis.com/auth/drive.file",
                    "token_type": "Bearer",
                    "id_token": _jwt(
                        {
                            "iss": "https://accounts.google.com",
                            "aud": "test-client",
                            "sub": GOOGLE_SUBJECT,
                            "exp": now + 3600,
                            "iat": now,
                        }
                    ),
                },
            )
        if code == "creep-code":
            return httpx.Response(
                200,
                json={
                    "access_token": "at-creep",
                    "refresh_token": REFRESH_TOKEN,
                    "expires_in": 3599,
                    "scope": "openid https://www.googleapis.com/auth/drive",
                    "token_type": "Bearer",
                    "id_token": _jwt(
                        {
                            "iss": "https://accounts.google.com",
                            "aud": "test-client",
                            "sub": GOOGLE_SUBJECT,
                            "exp": int(time.time()) + 3600,
                            "iat": int(time.time()),
                        }
                    ),
                },
            )
        return httpx.Response(400, json={"error": "invalid_grant"})
    if request.url.path == "/userinfo":
        return httpx.Response(200, json={"email": ACCOUNT_EMAIL, "name": "Priya"})
    return httpx.Response(404)


@pytest.fixture(scope="module")
def redis_url():
    with RedisContainer("redis:7") as container:
        yield f"redis://localhost:{container.get_exposed_port(6379)}"


@pytest.fixture(scope="module")
def api_client(mysql_url, redis_url):  # noqa: F811  (fixture import from test_db_integration)
    """TestClient wired to container MySQL + Redis + mock Google."""
    os.environ["NYAYA_DATABASE_URL"] = mysql_url
    os.environ["NYAYA_REDIS_URL"] = redis_url
    os.environ["NYAYA_DRIVE_CLIENT_ID"] = "test-client"
    os.environ["NYAYA_DRIVE_CLIENT_SECRET"] = "test-secret"
    os.environ["NYAYA_DRIVE_REDIRECT_URI"] = "http://localhost:8000/api/v1/drive/callback"
    os.environ["NYAYA_DRIVE_TOKEN_KEK"] = KEK_B64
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
    from app.modules.drive import get_google_client
    from app.services.drive_oauth import reset_state_store
    from app.services.email import DevEmailSender, EmailMessage, get_email_sender
    from app.services.google_drive import GoogleClient
    from app.services.lockout import reset_lockout_backend

    reset_redis()
    reset_lockout_backend()
    reset_state_store()

    captured: list[EmailMessage] = []
    app = create_app()
    app.dependency_overrides[get_email_sender] = lambda: DevEmailSender(sink=captured)
    app.dependency_overrides[get_google_client] = lambda: GoogleClient(
        base_url="http://mock.google", transport=MockTransport(_mock_google_handler)
    )
    with TestClient(app) as client:
        yield client, captured, redis_url


# --- helpers --------------------------------------------------------------------


def _register_and_login(client: TestClient, captured: list, email: str) -> str:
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
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    import re

    match = re.search(r"nl_session=([0-9a-f]{64})", resp.headers.get("set-cookie", ""))
    assert match, resp.headers.get("set-cookie")
    return match.group(1)


def _connect(client: TestClient, session_id: str) -> dict:
    resp = client.post(
        "/api/v1/drive/connect",
        json={"scope_level": "drive.file"},
        cookies={"nl_session": session_id},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def _state_from_authorize_url(authorize_url: str) -> str:
    return parse_qs(urlparse(authorize_url).query)["state"][0]


def _connection_row(db_url: str, connection_id: int):
    engine = create_engine(db_url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, google_subject, account_email, scope_level, "
                "refresh_token_enc, token_nonce, token_key_version, revoked_at "
                "FROM drive_connections WHERE id = :id"
            ),
            {"id": connection_id},
        ).one()
    engine.dispose()
    return row


def _decrypt_stored(db_url: str, connection_id: int) -> str:
    from app.services.drive_crypto import decrypt_refresh_token

    row = _connection_row(db_url, connection_id)
    return decrypt_refresh_token(
        row.refresh_token_enc,
        row.token_nonce,
        row.token_key_version,
        kek=base64.b64decode(KEK_B64),
    )


def _bootstrap_messages(redis_url: str) -> list[dict]:
    r = Redis.from_url(redis_url, decode_responses=True)
    msgs = r.lrange("sync", 0, -1)
    return [json.loads(m) for m in msgs]


# --- connect ----------------------------------------------------------------------


def test_connect_returns_authorize_url_and_pending_row(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.connect.ok@nyayademo.in")

    data = _connect(client, session_id)
    assert data["pending_connection_id"] > 0
    parsed = urlparse(data["authorize_url"])
    assert parsed.netloc == "accounts.google.com"
    assert parsed.path == "/o/oauth2/v2/auth"
    q = parse_qs(parsed.query)
    assert q["client_id"] == ["test-client"]
    assert q["redirect_uri"] == ["http://localhost:8000/api/v1/drive/callback"]
    assert q["response_type"] == ["code"]
    assert q["scope"] == ["openid https://www.googleapis.com/auth/drive.file"]
    assert len(q["state"][0]) == 64
    assert len(q["code_challenge"][0]) == 43
    assert q["code_challenge_method"] == ["S256"]
    assert q["prompt"] == ["consent"]

    cid = data["pending_connection_id"]
    row = _connection_row(mysql_url, cid)
    assert row.status == "pending"
    assert row.google_subject == ""
    assert row.scope_level == "app_scoped"
    assert row.refresh_token_enc == b""

    # state lives in Redis under the dr: prefix (G-14) with a ~10-minute TTL
    r = Redis.from_url(redis_url, decode_responses=True)
    state = _state_from_authorize_url(data["authorize_url"])
    ttl = r.ttl(f"dr:state:{state}")
    assert ttl is not None and 0 < ttl <= 600

    # audit row for the initiation
    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        audit = conn.execute(
            text(
                "SELECT action, target_kind, target_id FROM audit_logs "
                "WHERE action = 'drive.connect_started' AND target_id = :cid"
            ),
            {"cid": cid},
        ).one()
    engine.dispose()
    assert audit.target_kind == "drive_connection"


def test_connect_requires_auth(api_client):
    client, _, _ = api_client
    resp = client.post("/api/v1/drive/connect", json={"scope_level": "drive.file"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_connect_duplicate_in_flight_returns_409(api_client):
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.dup@nyayademo.in")
    _connect(client, session_id)
    resp = client.post(
        "/api/v1/drive/connect",
        json={"scope_level": "drive.file"},
        cookies={"nl_session": session_id},
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "drive.already_connected"


# --- callback happy path ------------------------------------------------------------


def test_callback_activates_connection_and_enqueues_bootstrap(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.callback.ok@nyayademo.in")
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])
    cid = data["pending_connection_id"]

    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text
    assert resp.headers["location"] == f"http://localhost:5173/drive?connected={cid}"

    row = _connection_row(mysql_url, cid)
    assert row.status == "active"
    assert row.google_subject == GOOGLE_SUBJECT
    assert row.account_email == ACCOUNT_EMAIL
    assert row.scope_level == "app_scoped"
    assert row.revoked_at is None
    assert row.refresh_token_enc != b""
    assert REFRESH_TOKEN.encode() not in row.refresh_token_enc  # no plaintext at rest
    assert _decrypt_stored(mysql_url, cid) == REFRESH_TOKEN

    # state was consumed (single-use)
    r = Redis.from_url(redis_url, decode_responses=True)
    assert r.get(f"dr:state:{state}") is None

    # audit row
    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        audit = conn.execute(
            text(
                "SELECT action, target_kind, target_id FROM audit_logs "
                "WHERE action = 'drive.connected' AND target_id = :cid"
            ),
            {"cid": cid},
        ).one()
    engine.dispose()
    assert audit.target_kind == "drive_connection"

    # bootstrap task enqueued on the sync queue
    msgs = _bootstrap_messages(redis_url)
    assert len(msgs) == 1
    assert msgs[0]["headers"]["task"] == BOOTSTRAP_TASK
    body = json.loads(base64.b64decode(msgs[0]["body"]))
    assert isinstance(body, list) and body[0] == [cid]  # [args, kwargs, embed]


# --- callback negatives ---------------------------------------------------------------


def test_callback_unknown_state_returns_400(api_client):
    client, _, _ = api_client
    resp = client.get(
        "/api/v1/drive/callback?code=good-code&state=" + "f" * 64, follow_redirects=False
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "drive.state_mismatch"


def test_callback_missing_params_return_400(api_client):
    client, _, _ = api_client
    resp = client.get("/api/v1/drive/callback", follow_redirects=False)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "drive.state_mismatch"


def test_callback_state_reuse_rejected(api_client):
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.reuse@nyayademo.in")
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])

    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text
    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "drive.state_mismatch"


def test_callback_scope_creep_rejected_and_row_stays_pending(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.creep@nyayademo.in")
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])
    cid = data["pending_connection_id"]

    resp = client.get(
        f"/api/v1/drive/callback?code=creep-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "drive.scope_creep"

    row = _connection_row(mysql_url, cid)
    assert row.status == "pending"  # not activated
    assert row.google_subject == ""


def test_callback_bad_code_returns_502(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.badcode@nyayademo.in")
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])
    cid = data["pending_connection_id"]

    resp = client.get(
        f"/api/v1/drive/callback?code=bogus-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 502, resp.text
    assert resp.json()["error"]["code"] == "drive.exchange_failed"

    row = _connection_row(mysql_url, cid)
    assert row.status == "pending"


def test_callback_orphaned_state_returns_400(api_client, mysql_url):  # noqa: F811
    """State blob references a pending row that vanished mid-flow."""
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.orphan@nyayademo.in")
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])
    cid = data["pending_connection_id"]

    engine = create_engine(mysql_url)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM drive_connections WHERE id = :id"), {"id": cid})
    engine.dispose()

    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "drive.state_mismatch"


# --- reconnect (§9.9) -------------------------------------------------------------------


def test_reconnect_adopts_existing_row(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.reconnect@nyayademo.in")

    # first connection
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])
    cid = data["pending_connection_id"]
    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text

    # revoke it (simulate disconnect) so the reconnect visibly re-activates
    engine = create_engine(mysql_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE drive_connections SET status = 'revoked', revoked_at = NOW(3) "
                "WHERE id = :id"
            ),
            {"id": cid},
        )
    engine.dispose()

    # second flow for the same Google subject
    data2 = _connect(client, session_id)
    state2 = _state_from_authorize_url(data2["authorize_url"])
    assert data2["pending_connection_id"] != cid
    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state2}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text
    assert resp.headers["location"] == f"http://localhost:5173/drive?connected={cid}"

    # the original row was adopted; the pending row was retired
    row = _connection_row(mysql_url, cid)
    assert row.status == "active"
    assert row.revoked_at is None
    assert row.google_subject == GOOGLE_SUBJECT
    assert _decrypt_stored(mysql_url, cid) == REFRESH_TOKEN

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        pending_left = conn.execute(
            text(
                "SELECT COUNT(*) FROM drive_connections WHERE id = :pid"
            ),
            {"pid": data2["pending_connection_id"]},
        ).scalar_one()
        total = conn.execute(
            text("SELECT COUNT(*) FROM drive_connections WHERE user_id = :uid"),
            {"uid": _user_id(mysql_url, session_id)},
        ).scalar_one()
    engine.dispose()
    assert pending_left == 0
    assert total == 1


def _user_id(db_url: str, session_id: str) -> int:
    engine = create_engine(db_url)
    with engine.connect() as conn:
        uid = conn.execute(
            text("SELECT user_id FROM user_sessions WHERE session_id = :sid"),
            {"sid": session_id},
        ).scalar_one()
    engine.dispose()
    return uid


# --- accounts ------------------------------------------------------------------------------


def test_accounts_lists_connection_with_readiness(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.accounts@nyayademo.in")
    data = _connect(client, session_id)
    state = _state_from_authorize_url(data["authorize_url"])
    cid = data["pending_connection_id"]
    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text

    resp = client.get("/api/v1/drive/accounts", cookies={"nl_session": session_id})
    assert resp.status_code == 200, resp.text
    items = resp.json()["data"]
    assert len(items) == 1
    item = items[0]
    assert item == {
        "connection_id": cid,
        "account_email": ACCOUNT_EMAIL,
        "scope_level": "app_scoped",
        "status": "active",
        "root_folder_ready": False,  # no root folder yet (bootstrap is F2.4)
    }

    # another user sees nothing (cross-user isolation)
    other = _register_and_login(client, captured, "drive.accounts.other@nyayademo.in")
    resp = client.get("/api/v1/drive/accounts", cookies={"nl_session": other})
    assert resp.status_code == 200
    assert resp.json()["data"] == []


def test_accounts_requires_auth(api_client):
    client, _, _ = api_client
    resp = client.get("/api/v1/drive/accounts")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "auth.invalid_session"
