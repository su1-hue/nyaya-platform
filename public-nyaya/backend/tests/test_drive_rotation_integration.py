"""Integration: drive token key rotation (F2.3) — mock Google, real MySQL 8.4 + Redis 7.

Covers §9.5 key rotation end to end:
- connect under KEK v1, then rotate to v2 via the beat task (eager apply)
- re-wrapped row: version bumped, DEK layer changed, token layer untouched,
  decrypts under the new KEK, old KEK no longer works
- no-op when all rows are current; chained rotation v2 -> v3
- pending (no ciphertext) and destroyed (revoked) rows are skipped
- dump-grep: the plaintext refresh token appears nowhere in a full DB dump

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx import MockTransport
from sqlalchemy import create_engine, text
from testcontainers.community.redis import RedisContainer

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

TERMS = "2026.12.29-1"
PASSWORD = "correct-horse-battery"
KEK1_B64 = base64.b64encode(os.urandom(32)).decode()
KEK2_B64 = base64.b64encode(os.urandom(32)).decode()
KEK3_B64 = base64.b64encode(os.urandom(32)).decode()

REFRESH_TOKEN = "1//ref-rotation-secret"
GOOGLE_SUBJECT = "google-sub-888"
ACCOUNT_EMAIL = "ravi.rotation@gmail.com"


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
        if form.get("code") == "good-code":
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
        return httpx.Response(400, json={"error": "invalid_grant"})
    if request.url.path == "/userinfo":
        return httpx.Response(200, json={"email": ACCOUNT_EMAIL, "name": "Ravi"})
    return httpx.Response(404)


@pytest.fixture(scope="module")
def redis_url():
    with RedisContainer("redis:7") as container:
        yield f"redis://localhost:{container.get_exposed_port(6379)}"


@pytest.fixture(scope="module")
def api_client(mysql_url, redis_url):  # noqa: F811  (fixture import from test_db_integration)
    """TestClient wired to container MySQL + Redis + mock Google, KEK v1."""
    os.environ["NYAYA_DATABASE_URL"] = mysql_url
    os.environ["NYAYA_REDIS_URL"] = redis_url
    os.environ["NYAYA_DRIVE_CLIENT_ID"] = "test-client"
    os.environ["NYAYA_DRIVE_CLIENT_SECRET"] = "test-secret"
    os.environ["NYAYA_DRIVE_REDIRECT_URI"] = "http://localhost:8000/api/v1/drive/callback"
    os.environ["NYAYA_DRIVE_TOKEN_KEK"] = KEK1_B64
    os.environ.pop("NYAYA_DRIVE_TOKEN_KEY_VERSION", None)
    for name in [n for n in os.environ if n.startswith("NYAYA_DRIVE_TOKEN_KEK_V")]:
        os.environ.pop(name)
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


@pytest.fixture(autouse=True)
def _settings_cache():
    """Refresh the cached settings after each test (env vars are monkeypatched)."""
    from app.core.config import get_settings

    yield
    get_settings.cache_clear()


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
    match = re.search(r"nl_session=([0-9a-f]{64})", resp.headers.get("set-cookie", ""))
    assert match, resp.headers.get("set-cookie")
    return match.group(1)


def _connect_and_callback(client: TestClient, session_id: str) -> int:
    resp = client.post(
        "/api/v1/drive/connect",
        json={"scope_level": "drive.file"},
        cookies={"nl_session": session_id},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    state = parse_qs(urlparse(data["authorize_url"]).query)["state"][0]
    resp = client.get(
        f"/api/v1/drive/callback?code=good-code&state={state}", follow_redirects=False
    )
    assert resp.status_code == 302, resp.text
    return int(data["pending_connection_id"])


def _token_row(db_url: str, connection_id: int):
    engine = create_engine(db_url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT status, token_key_version, refresh_token_enc, token_nonce "
                "FROM drive_connections WHERE id = :id"
            ),
            {"id": connection_id},
        ).one()
    engine.dispose()
    return row


def _run_rotation() -> dict:
    from app.workers.tasks.sync import drive_rotate_tokens

    return drive_rotate_tokens.apply(args=[500]).get()


def _set_rotation_env(
    monkeypatch, current_b64: str, current_version: int, archived: dict[int, str]
):
    from app.core.config import get_settings

    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEY_VERSION", str(current_version))
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", current_b64)
    for version, b64 in archived.items():
        monkeypatch.setenv(f"NYAYA_DRIVE_TOKEN_KEK_V{version}", b64)
    get_settings.cache_clear()


@pytest.fixture(scope="module")
def connected_cid(api_client, mysql_url):  # noqa: F811
    """One live connection under KEK v1 (the rotation subject)."""
    client, captured, _ = api_client
    session_id = _register_and_login(client, captured, "drive.rotator@nyayademo.in")
    cid = _connect_and_callback(client, session_id)
    yield cid


# --- rotation ---------------------------------------------------------------------


def test_connect_creates_v1_row(connected_cid, mysql_url):  # noqa: F811
    row = _token_row(mysql_url, connected_cid)
    assert row.status == "active"
    assert row.token_key_version == 1
    from app.services.drive_crypto import decrypt_refresh_token

    assert decrypt_refresh_token(
        row.refresh_token_enc, row.token_nonce, 1, kek=base64.b64decode(KEK1_B64)
    ) == REFRESH_TOKEN


def test_rotation_rewraps_to_v2(connected_cid, mysql_url, monkeypatch):  # noqa: F811
    from app.services.drive_crypto import DriveCryptoError, decrypt_refresh_token

    before = _token_row(mysql_url, connected_cid)
    _set_rotation_env(monkeypatch, KEK2_B64, 2, {1: KEK1_B64})

    report = _run_rotation()
    assert report == {"rotated": 1, "failed": 0, "current_version": 2}

    row = _token_row(mysql_url, connected_cid)
    assert row.token_key_version == 2
    # token layer untouched; DEK layer re-wrapped
    assert row.token_nonce == before.token_nonce
    assert row.refresh_token_enc[60:] == before.refresh_token_enc[60:]
    assert row.refresh_token_enc[:60] != before.refresh_token_enc[:60]
    # decrypts under the new KEK
    assert (
        decrypt_refresh_token(
            row.refresh_token_enc, row.token_nonce, 2, kek=base64.b64decode(KEK2_B64)
        )
        == REFRESH_TOKEN
    )
    # the old KEK can no longer unwrap the DEK
    with pytest.raises(DriveCryptoError):
        decrypt_refresh_token(
            row.refresh_token_enc, row.token_nonce, 2, kek=base64.b64decode(KEK1_B64)
        )


def test_rotation_no_op_when_all_current(connected_cid, monkeypatch):  # noqa: F811
    _set_rotation_env(monkeypatch, KEK2_B64, 2, {1: KEK1_B64})
    assert _run_rotation() == {"rotated": 0, "failed": 0, "current_version": 2}


def test_chained_rotation_to_v3(connected_cid, mysql_url, monkeypatch):  # noqa: F811
    from app.services.drive_crypto import decrypt_refresh_token

    _set_rotation_env(monkeypatch, KEK3_B64, 3, {1: KEK1_B64, 2: KEK2_B64})
    report = _run_rotation()
    assert report == {"rotated": 1, "failed": 0, "current_version": 3}

    row = _token_row(mysql_url, connected_cid)
    assert row.token_key_version == 3
    assert (
        decrypt_refresh_token(
            row.refresh_token_enc, row.token_nonce, 3, kek=base64.b64decode(KEK3_B64)
        )
        == REFRESH_TOKEN
    )


def test_pending_and_destroyed_rows_skipped(connected_cid, mysql_url, monkeypatch):  # noqa: F811
    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        user_id = conn.execute(
            text("SELECT user_id FROM drive_connections WHERE id = :id"),
            {"id": connected_cid},
        ).scalar_one()
    with engine.begin() as conn:
        # pending row: no ciphertext yet (OAuth in flight)
        conn.execute(
            text(
                "INSERT INTO drive_connections (user_id, google_subject, scope_level, status, "
                "refresh_token_enc, token_nonce, token_key_version) "
                "VALUES (:uid, 'pending-sub-1', 'app_scoped', 'pending', '', '', 0)"
            ),
            {"uid": user_id},
        )
        pending_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
        # destroyed row: revoked with zeroed ciphertext (simulates §22.7 erasure)
        conn.execute(
            text(
                "INSERT INTO drive_connections (user_id, google_subject, scope_level, status, "
                "refresh_token_enc, token_nonce, token_key_version, revoked_at) "
                "VALUES (:uid, 'destroyed-sub-1', 'app_scoped', 'revoked', "
                "REPEAT(0x00, 100), REPEAT(0x00, 12), 1, NOW(3))"
            ),
            {"uid": user_id},
        )
    engine.dispose()

    _set_rotation_env(monkeypatch, KEK3_B64, 3, {1: KEK1_B64, 2: KEK2_B64})
    report = _run_rotation()
    assert report == {"rotated": 0, "failed": 0, "current_version": 3}

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        untouched = conn.execute(
            text(
                "SELECT token_key_version, refresh_token_enc FROM drive_connections "
                "WHERE id = :id"
            ),
            {"id": pending_id},
        ).one()
    engine.dispose()
    assert untouched.token_key_version == 0
    assert untouched.refresh_token_enc == b""


# --- dump-grep: no plaintext token anywhere in the DB ------------------------------


def test_dump_has_no_plaintext_token(connected_cid, mysql_url):  # noqa: F811
    """Serialize every row of every table; the refresh token must not appear."""
    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        tables = [
            r[0]
            for r in conn.execute(
                text(
                    "SELECT TABLE_NAME FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE()"
                )
            )
        ]
        dump_cells: list[str] = []
        for table in tables:
            for row in conn.execute(text(f"SELECT * FROM `{table}`")):  # noqa: S608
                for cell in row:
                    if isinstance(cell, (bytes, bytearray)):
                        dump_cells.append(bytes(cell).hex())
                        dump_cells.append(bytes(cell).decode("latin-1"))
                    else:
                        dump_cells.append(str(cell))
    engine.dispose()

    dump = "\n".join(dump_cells)
    assert REFRESH_TOKEN not in dump
    assert REFRESH_TOKEN.encode("utf-8").hex() not in dump
    # and not in any single column value either
    assert all(REFRESH_TOKEN not in cell for cell in dump_cells)
