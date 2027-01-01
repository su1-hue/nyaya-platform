"""Integration: negative isolation suite for the Phase 1 identity API (F1.12).

Arch §21.1/§21.2 negative behaviour:
- wrong / expired / consumed tokens (verify-email, password-reset confirm)
- no-oracle errors (login, password-reset request)
- session negatives: missing, garbage, revoked, expired cookies
- cross-user isolation: sessions, profile, consents are strictly scoped
- session fixation: a pre-set cookie is replaced on login
- audit rows present for every mutation (Phase 1 gate)

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import subprocess
import sys
from datetime import UTC, datetime, timedelta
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
NEW_PASSWORD = "new-correct-horse-7"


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


# --- hygiene ------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_cookies(api_client):
    """TestClient keeps a cookie jar across requests; every test in this
    suite passes cookies explicitly, so start each one with a clean jar."""
    api_client[0].cookies.clear()
    yield


# --- helpers -----------------------------------------------------------------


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


def _make_session(client: TestClient, captured: list, email: str) -> tuple[str, str]:
    """Register + login; return (logical_code, session_id)."""
    user_id = _register(client, captured, email)
    resp = _login(client, email)
    assert resp.status_code == 200, resp.text
    return user_id, _cookie_session_id(resp)


def _insert_token(
    engine, user_id: int, purpose: str, token: str, *, expires_in: timedelta = timedelta(minutes=30)
) -> None:
    """Insert an email_verifications row for a known plaintext token.

    The expiry is computed in Python (naive UTC, matching the app's
    ``utcnow()``) rather than via ``DATE_ADD(NOW(), :delta)`` — PyMySQL's
    timedelta escaping is unreliable for negative intervals.
    """
    expires_at = datetime.now(UTC).replace(tzinfo=None) + expires_in
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO email_verifications (user_id, purpose, token_hash, expires_at, "
                "created_at) VALUES (:uid, :purpose, :hash, :expires_at, NOW())"
            ),
            {
                "uid": user_id,
                "purpose": purpose,
                "hash": hashlib.sha256(token.encode()).hexdigest(),
                "expires_at": expires_at,
            },
        )


def _user_pk(engine, logical_code: str) -> int:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT id FROM users WHERE logical_code = :lc"), {"lc": logical_code}
        ).scalar_one()


def _audit_count(engine, action: str) -> int:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT COUNT(*) FROM audit_logs WHERE action = :a"), {"a": action}
        ).scalar_one()


# --- token negatives (arch §21.1) ---------------------------------------------


def test_verify_email_wrong_token_is_404_no_oracle(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    user_id = _register(client, captured, "neg.verify-wrong@example.com")
    pk = _user_pk(engine, user_id)
    _insert_token(engine, pk, "verify_email", secrets.token_hex(32))

    resp = client.post("/api/v1/auth/verify-email", json={"token": "f" * 64})
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_verify_email_expired_token_is_404(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    user_id = _register(client, captured, "neg.verify-expired@example.com")
    pk = _user_pk(engine, user_id)
    token = secrets.token_hex(32)
    _insert_token(engine, pk, "verify_email", token, expires_in=timedelta(seconds=-60))

    resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_verify_email_consumed_token_is_404(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    user_id = _register(client, captured, "neg.verify-consumed@example.com")
    pk = _user_pk(engine, user_id)
    token = secrets.token_hex(32)
    _insert_token(engine, pk, "verify_email", token)

    first = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert first.status_code == 200, first.text

    second = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert second.status_code == 404, second.text
    assert second.json()["error"]["code"] == "auth.token_invalid"


def test_verify_token_bound_to_issuing_user(api_client, mysql_url):  # noqa: F811
    """A's verification token cannot flip B's email_verified_at."""
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    user_a = _register(client, captured, "neg.verify-bound-a@example.com")
    user_b = _register(client, captured, "neg.verify-bound-b@example.com")
    pk_a = _user_pk(engine, user_a)
    pk_b = _user_pk(engine, user_b)
    token = secrets.token_hex(32)
    _insert_token(engine, pk_a, "verify_email", token)

    resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 200, resp.text

    with engine.connect() as conn:
        verified_a = conn.execute(
            text("SELECT email_verified_at IS NOT NULL FROM users WHERE id = :id"),
            {"id": pk_a},
        ).scalar_one()
        verified_b = conn.execute(
            text("SELECT email_verified_at IS NOT NULL FROM users WHERE id = :id"),
            {"id": pk_b},
        ).scalar_one()
    assert verified_a  # PyMySQL returns 1/0, not bool, for IS NOT NULL
    assert not verified_b


# --- login negatives (no oracle, lockout, fixation) ----------------------------


def test_login_wrong_password_matches_unknown_email(api_client):
    """Both failures produce the identical 401 body — no account-existence oracle."""
    client, _, _ = api_client
    known = "neg.oracle@example.com"
    _register(client, [], known)
    wrong = _login(client, known, "definitely-wrong-pass")
    unknown = _login(client, "nobody-here@example.com", "whatever-pass-1")

    assert wrong.status_code == 401
    assert unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "auth.invalid_credentials"


def test_login_lockout_after_five_failures(api_client):
    client, _, _ = api_client
    email = "neg.locked@example.com"
    _register(client, [], email)
    for _ in range(5):
        resp = _login(client, email, "wrong-password-1")
        assert resp.status_code == 401

    resp = _login(client, email, PASSWORD)  # even the right password is refused
    assert resp.status_code == 423, resp.text
    assert resp.json()["error"]["code"] == "auth.locked"


def test_session_fixation_cookie_replaced_on_login(api_client, mysql_url):  # noqa: F811
    """A forged nl_session set before login must not survive the login."""
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    email = "neg.fixation@example.com"
    _register(client, captured, email)
    forged = "a" * 64

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        cookies={"nl_session": forged},
    )
    assert resp.status_code == 200, resp.text
    issued = _cookie_session_id(resp)
    assert issued != forged

    with engine.connect() as conn:
        forged_rows = conn.execute(
            text("SELECT COUNT(*) FROM user_sessions WHERE session_id = :sid"), {"sid": forged}
        ).scalar_one()
    assert forged_rows == 0


# --- reset / change negatives ---------------------------------------------------


def test_reset_confirm_wrong_token_leaves_password_untouched(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    email = "neg.reset-wrong@example.com"
    user_id = _register(client, captured, email)
    pk = _user_pk(engine, user_id)
    _insert_token(engine, pk, "password_reset", secrets.token_hex(32))

    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "e" * 64, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"

    assert _login(client, email, PASSWORD).status_code == 200  # old password still works
    assert _login(client, email, NEW_PASSWORD).status_code == 401


def test_reset_confirm_expired_token_is_404(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    email = "neg.reset-expired@example.com"
    user_id = _register(client, captured, email)
    pk = _user_pk(engine, user_id)
    token = secrets.token_hex(32)
    _insert_token(engine, pk, "password_reset", token, expires_in=timedelta(seconds=-60))

    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "auth.token_invalid"


def test_reset_token_bound_to_issuing_user(api_client, mysql_url):  # noqa: F811
    """A reset token minted for A changes A's password — never B's."""
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    email_a = "neg.reset-bound-a@example.com"
    email_b = "neg.reset-bound-b@example.com"
    user_a = _register(client, captured, email_a)
    user_b = _register(client, captured, email_b)
    pk_a = _user_pk(engine, user_a)
    pk_b = _user_pk(engine, user_b)
    token = secrets.token_hex(32)
    _insert_token(engine, pk_a, "password_reset", token)

    resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 200, resp.text

    # A's password changed; B's is untouched.
    assert _login(client, email_a, NEW_PASSWORD).status_code == 200
    assert _login(client, email_a, PASSWORD).status_code == 401
    assert _login(client, email_b, PASSWORD).status_code == 200
    assert _login(client, email_b, NEW_PASSWORD).status_code == 401

    with engine.connect() as conn:
        hash_a = conn.execute(
            text("SELECT password_hash FROM users WHERE id = :id"), {"id": pk_a}
        ).scalar_one()
        hash_b = conn.execute(
            text("SELECT password_hash FROM users WHERE id = :id"), {"id": pk_b}
        ).scalar_one()
    assert hash_a != hash_b


def test_change_password_wrong_current_is_401(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    email = "neg.changepw@example.com"
    _register(client, captured, email)
    resp = _login(client, email)
    sid = _cookie_session_id(resp)

    wrong = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "not-the-password", "new_password": NEW_PASSWORD},
        cookies={"nl_session": sid},
    )
    assert wrong.status_code == 401, wrong.text
    assert wrong.json()["error"]["code"] == "auth.wrong_password"

    assert _login(client, email, PASSWORD).status_code == 200  # unchanged


# --- session negatives (missing / garbage / revoked / expired) -------------------


def test_me_without_session_is_401(api_client):
    client, _, _ = api_client
    resp = client.get("/api/v1/users/me")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_me_with_garbage_session_is_401(api_client):
    client, _, _ = api_client
    resp = client.get("/api/v1/users/me", cookies={"nl_session": "b" * 64})
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_me_with_revoked_session_is_401(api_client):
    client, captured, _ = api_client
    email = "neg.revoked@example.com"
    _, sid = _make_session(client, captured, email)

    assert client.post("/api/v1/auth/logout", cookies={"nl_session": sid}).status_code == 200
    resp = client.get("/api/v1/users/me", cookies={"nl_session": sid})
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_session"


def test_me_with_expired_session_is_401(api_client, mysql_url, redis_url):  # noqa: F811
    client, captured, redis_url_str = api_client
    engine = create_engine(mysql_url)
    email = "neg.expired@example.com"
    _, sid = _make_session(client, captured, email)

    # Expire the row in the DB and evict the warm cache entry.
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE user_sessions SET expires_at = NOW() - INTERVAL 1 SECOND "
                 "WHERE session_id = :sid"),
            {"sid": sid},
        )
    Redis.from_url(redis_url_str).delete(f"sess:{sid}")

    resp = client.get("/api/v1/users/me", cookies={"nl_session": sid})
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "auth.invalid_session"


# --- cross-user isolation (arch §21.2, §22.3) -------------------------------------


def test_cross_user_session_delete_is_404(api_client, mysql_url):  # noqa: F811
    """A cannot kill B's session; the 404 reveals nothing about B (no 403 oracle)."""
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    _, sid_a = _make_session(client, captured, "neg.xuser-a@example.com")
    _, sid_b = _make_session(client, captured, "neg.xuser-b@example.com")

    resp = client.delete(f"/api/v1/users/me/sessions/{sid_b}", cookies={"nl_session": sid_a})
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "user.session_not_found"

    # B's session is untouched.
    me_b = client.get("/api/v1/users/me", cookies={"nl_session": sid_b})
    assert me_b.status_code == 200
    assert me_b.json()["data"]["user"]["email"] == "neg.xuser-b@example.com"

    with engine.connect() as conn:
        revoked = conn.execute(
            text("SELECT revoked_at IS NOT NULL FROM user_sessions WHERE session_id = :sid"),
            {"sid": sid_b},
        ).scalar_one()
    assert not revoked


def test_cross_user_logout_all_only_kills_own_sessions(api_client, mysql_url):  # noqa: F811
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    _, sid_a = _make_session(client, captured, "neg.xlogout-a@example.com")
    _, sid_b = _make_session(client, captured, "neg.xlogout-b@example.com")

    resp = client.post("/api/v1/users/me/sessions/logout-all", cookies={"nl_session": sid_a})
    assert resp.status_code == 200, resp.text

    assert client.get("/api/v1/users/me", cookies={"nl_session": sid_a}).status_code == 401
    assert client.get("/api/v1/users/me", cookies={"nl_session": sid_b}).status_code == 200

    with engine.connect() as conn:
        revoked_a = conn.execute(
            text("SELECT revoked_at IS NOT NULL FROM user_sessions WHERE session_id = :sid"),
            {"sid": sid_a},
        ).scalar_one()
        revoked_b = conn.execute(
            text("SELECT revoked_at IS NOT NULL FROM user_sessions WHERE session_id = :sid"),
            {"sid": sid_b},
        ).scalar_one()
    assert revoked_a
    assert not revoked_b


def test_cross_user_profile_and_consents_are_scoped(api_client, mysql_url):  # noqa: F811
    """Profile writes and consent withdrawals only ever touch the caller's rows."""
    client, captured, _ = api_client
    engine = create_engine(mysql_url)
    _, sid_a = _make_session(client, captured, "neg.xprofile-a@example.com")
    _, sid_b = _make_session(client, captured, "neg.xprofile-b@example.com")

    upd = client.put(
        "/api/v1/users/me/profile",
        json={"display_name": "Only A", "language": "en"},
        cookies={"nl_session": sid_a},
    )
    assert upd.status_code == 200, upd.text

    me_a = client.get("/api/v1/users/me", cookies={"nl_session": sid_a}).json()["data"]
    me_b = client.get("/api/v1/users/me", cookies={"nl_session": sid_b}).json()["data"]
    assert me_a["profile"]["full_name"] == "Only A"
    assert me_b["profile"]["full_name"] != "Only A"

    wd = client.post(
        "/api/v1/consents/marketing/withdraw",
        json={},
        cookies={"nl_session": sid_a},
    )
    assert wd.status_code == 404  # A never granted marketing — nothing to withdraw
    assert wd.json()["error"]["code"] == "consent.unknown_purpose"

    # B's ledger is untouched by A's traffic.
    b_consents = client.get("/api/v1/consents", cookies={"nl_session": sid_b}).json()["data"]
    assert {c["purpose"] for c in b_consents} == {"platform_terms"}
    assert all(c["granted"] for c in b_consents)

    with engine.connect() as conn:
        a_rows = conn.execute(
            text(
                "SELECT COUNT(*) FROM user_consents uc JOIN users u ON u.id = uc.user_id "
                "WHERE u.logical_code = (SELECT logical_code FROM users "
                "WHERE email = :email) AND uc.purpose = 'marketing'"
            ),
            {"email": "neg.xprofile-a@example.com"},
        ).scalar_one()
    assert a_rows == 0  # no withdrawal row was created for A


# --- audit coverage (Phase 1 gate: audit row for every mutation) -------------------


def test_happy_mutations_each_succeed(api_client):
    """Perform the mutations the negative tests above only exercise in
    failure (reset request, change-password, single-session revoke, consent
    withdrawal) so the audit test below can assert on their rows too."""
    client, captured, _ = api_client

    # auth.password_reset_requested
    email = "neg.happy@example.com"
    _register(client, captured, email)
    resp = client.post("/api/v1/auth/password-reset", json={"email": email})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["sent"] is True

    # auth.password_changed (keeps the caller's own session alive)
    sid = _cookie_session_id(_login(client, email))
    changed = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        cookies={"nl_session": sid},
    )
    assert changed.status_code == 200, changed.text

    # user.session_revoked (kill the other session, keep the current one)
    sid2 = _cookie_session_id(_login(client, email, NEW_PASSWORD))
    killed = client.delete(f"/api/v1/users/me/sessions/{sid}", cookies={"nl_session": sid2})
    assert killed.status_code == 200, killed.text
    assert client.get("/api/v1/users/me", cookies={"nl_session": sid2}).status_code == 200

    # user.consent_withdrawn (needs a previously granted marketing consent)
    email2 = "neg.happy-consent@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email2,
            "password": PASSWORD,
            "language": "en",
            "role": "citizen",
            "terms_version_accepted": TERMS,
            "consents": [
                {"purpose": "platform_terms", "granted": True},
                {"purpose": "marketing", "granted": True},
            ],
        },
    )
    assert reg.status_code == 201, reg.text
    sid3 = _cookie_session_id(_login(client, email2))
    wd = client.post(
        "/api/v1/consents/marketing/withdraw", json={}, cookies={"nl_session": sid3}
    )
    assert wd.status_code == 200, wd.text
    assert wd.json()["data"]["ok"] is True


def test_audit_rows_present_for_every_mutation(api_client, mysql_url):  # noqa: F811
    """Every mutation performed by this suite left an audit row behind."""
    client, captured, _ = api_client
    engine = create_engine(mysql_url)

    expected_actions = [
        "auth.register",
        "auth.email_verified",
        "auth.login",
        "auth.logout",
        "auth.password_reset_requested",
        "auth.password_reset",
        "auth.password_changed",
        "user.profile_updated",
        "user.session_revoked",
        "user.sessions_revoked_all",
        "user.consent_withdrawn",
    ]
    missing = [a for a in expected_actions if _audit_count(engine, a) == 0]
    assert not missing, f"mutations without audit rows: {missing}"
