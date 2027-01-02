"""Unit tests for F2.2: PKCE, OAuth state store, scopes, id_token, token crypto.

Pure in-memory fakes only (no Redis/MySQL). Run with: pytest -m "not integration"
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import pytest

from app.core.config import get_settings
from app.services import drive_crypto
from app.services.drive_crypto import (
    DEFAULT_KEY_VERSION,
    DriveCryptoError,
    decrypt_refresh_token,
    destroy_tokens,
    encrypt_refresh_token,
    load_kek,
)
from app.services.drive_oauth import (
    MemoryStateStore,
    new_state,
    scope_level_for_request,
    scopes_for_level,
)
from app.services.google_drive import (
    OPENID_SCOPE,
    SCOPE_DRIVE_FILE,
    SCOPE_DRIVE_FULL,
    SCOPE_DRIVE_READONLY,
    GoogleExchangeError,
    InvalidIdTokenError,
    ScopeCreepError,
    assert_scopes,
    build_authorize_url,
    parse_id_token,
    pkce_pair,
)

KEK = base64.b64encode(b"k" * 32).decode("ascii")
OTHER_KEK = base64.b64encode(b"x" * 32).decode("ascii")


def _jwt(claims: dict) -> str:
    """Unsigned JWT (header.payload.signature) — signature is not verified."""

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    header = b64(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = b64(json.dumps(claims).encode())
    return f"{header}.{payload}.c2ln"


# --- PKCE (RFC 7636 S256) -----------------------------------------------------


def test_pkce_pair_shape_and_math():
    verifier, challenge = pkce_pair()
    assert len(verifier) == 43  # 32 random bytes -> 43 base64url chars
    decoded = base64.urlsafe_b64decode(verifier + "==")
    assert verifier == base64.urlsafe_b64encode(decoded).rstrip(b"=").decode()
    digest = hashlib.sha256(verifier.encode()).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert challenge == expected
    assert pkce_pair() != pkce_pair()


# --- state store (in-memory) ---------------------------------------------------


def test_state_is_256_bit_hex_and_unique():
    s1, s2 = new_state(), new_state()
    assert len(s1) == 64
    int(s1, 16)  # hex
    assert s1 != s2


def test_memory_state_single_use():
    store = MemoryStateStore()
    store.put("st", '{"a":1}', ttl_seconds=600)
    assert store.consume("st") == '{"a":1}'
    assert store.consume("st") is None  # consumed
    assert store.consume("never") is None


def test_memory_state_expiry():
    store = MemoryStateStore()
    store.put("st", "blob", ttl_seconds=-1)  # already expired
    assert store.consume("st") is None


# --- scope mapping (arch §9.2) --------------------------------------------------


def test_scopes_for_level():
    assert scopes_for_level("drive.file") == [OPENID_SCOPE, SCOPE_DRIVE_FILE]
    assert scopes_for_level("drive.readonly") == [OPENID_SCOPE, SCOPE_DRIVE_READONLY]
    assert scope_level_for_request("drive.file") == "app_scoped"
    assert scope_level_for_request("drive.readonly") == "read_only_import"


def test_authorize_url_contents():
    url = build_authorize_url(
        client_id="cid-123",
        redirect_uri="http://localhost:8000/api/v1/drive/callback",
        scopes=[OPENID_SCOPE, SCOPE_DRIVE_FILE],
        state="ab" * 32,
        code_challenge="ch-43-chars-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    )
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.google.com"
    assert parsed.path == "/o/oauth2/v2/auth"
    q = parse_qs(parsed.query)
    assert q["client_id"] == ["cid-123"]
    assert q["redirect_uri"] == ["http://localhost:8000/api/v1/drive/callback"]
    assert q["response_type"] == ["code"]
    assert q["scope"] == [f"{OPENID_SCOPE} {SCOPE_DRIVE_FILE}"]
    assert q["state"] == ["ab" * 32]
    assert q["code_challenge"] == ["ch-43-chars-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"]
    assert q["code_challenge_method"] == ["S256"]
    assert q["prompt"] == ["consent"]


# --- scope assertion (§9.2 data minimization) -----------------------------------


def test_assert_scopes_accepts_exact_grant():
    requested = scopes_for_level("drive.file")
    assert_scopes(" ".join(requested), requested)  # no raise


def test_assert_scopes_rejects_full_drive_scope():
    with pytest.raises(ScopeCreepError):
        assert_scopes(f"openid {SCOPE_DRIVE_FULL}", scopes_for_level("drive.file"))


def test_assert_scopes_rejects_extra_scope():
    with pytest.raises(ScopeCreepError):
        assert_scopes(
            f"openid {SCOPE_DRIVE_FILE} https://www.googleapis.com/auth/calendar.readonly",
            scopes_for_level("drive.file"),
        )


def test_assert_scopes_rejects_missing_drive_file():
    with pytest.raises(ScopeCreepError):
        assert_scopes("openid", scopes_for_level("drive.file"))


# --- id_token claim validation ----------------------------------------------------


NOW = datetime(2027, 1, 2, 12, 0, 0)  # treated as naive UTC
NOW_TS = int(NOW.replace(tzinfo=UTC).timestamp())


def _valid_id_token(**overrides) -> str:
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "test-client",
        "sub": "google-subject-1",
        "exp": NOW_TS + 3600,
        "iat": NOW_TS - 60,
    }
    claims.update(overrides)
    return _jwt(claims)


def test_parse_id_token_valid():
    claims = parse_id_token(_valid_id_token(), client_id="test-client", now=NOW)
    assert claims["sub"] == "google-subject-1"


def test_parse_id_token_accepts_audience_list():
    claims = parse_id_token(
        _valid_id_token(aud=["other", "test-client"]), client_id="test-client", now=NOW
    )
    assert claims["sub"] == "google-subject-1"


def test_parse_id_token_rejects_wrong_audience():
    with pytest.raises(InvalidIdTokenError):
        parse_id_token(_valid_id_token(aud="someone-else"), client_id="test-client", now=NOW)


def test_parse_id_token_rejects_expired():
    with pytest.raises(InvalidIdTokenError):
        parse_id_token(
            _valid_id_token(exp=NOW_TS - 120, iat=NOW_TS - 600), client_id="test-client", now=NOW
        )


def test_parse_id_token_rejects_future_iat():
    with pytest.raises(InvalidIdTokenError):
        parse_id_token(
            _valid_id_token(iat=NOW_TS + 120, exp=NOW_TS + 600), client_id="test-client", now=NOW
        )


def test_parse_id_token_rejects_bad_issuer():
    with pytest.raises(InvalidIdTokenError):
        parse_id_token(
            _valid_id_token(iss="https://evil.example.com"), client_id="test-client", now=NOW
        )


def test_parse_id_token_rejects_malformed():
    with pytest.raises(InvalidIdTokenError):
        parse_id_token("not-a-jwt", client_id="test-client", now=NOW)
    with pytest.raises(InvalidIdTokenError):
        parse_id_token(_valid_id_token(sub=""), client_id="test-client", now=NOW)


# --- refresh-token envelope crypto (§9.5) ------------------------------------------


def test_crypto_round_trip():
    kek = base64.b64decode(KEK)
    blob, nonce, version = encrypt_refresh_token("1///refresh-secret", kek=kek)
    assert version == DEFAULT_KEY_VERSION
    assert len(nonce) == 12
    assert b"refresh-secret" not in blob  # no plaintext in the stored bytes
    assert decrypt_refresh_token(blob, nonce, version, kek=kek) == "1///refresh-secret"


def test_crypto_tamper_detected():
    kek = base64.b64decode(KEK)
    blob, nonce, version = encrypt_refresh_token("rt", kek=kek)
    tampered = bytearray(blob)
    tampered[-1] ^= 0x01  # flip a bit in the GCM tag
    with pytest.raises(DriveCryptoError):
        drive_crypto.decrypt_refresh_token(bytes(tampered), nonce, version, kek=kek)


def test_crypto_wrong_kek_rejected():
    kek = base64.b64decode(KEK)
    other = base64.b64decode(OTHER_KEK)
    blob, nonce, version = encrypt_refresh_token("rt", kek=kek)
    with pytest.raises(DriveCryptoError):
        drive_crypto.decrypt_refresh_token(blob, nonce, version, kek=other)


def test_crypto_unknown_key_version_rejected(monkeypatch):
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", KEK)
    get_settings.cache_clear()
    kek = base64.b64decode(KEK)
    blob, nonce, _ = encrypt_refresh_token("rt", kek=kek)
    # no KEK is configured for version 99 -> decryption must refuse
    with pytest.raises(DriveCryptoError):
        drive_crypto.decrypt_refresh_token(blob, nonce, 99)


def test_crypto_budget_enforced():
    kek = base64.b64decode(KEK)
    with pytest.raises(DriveCryptoError):
        encrypt_refresh_token("r" * 10000, kek=kek)


def test_destroy_tokens_zeros_in_place():
    kek = base64.b64decode(KEK)
    blob, nonce, _ = encrypt_refresh_token("rt", kek=kek)
    blob_b, nonce_b = bytearray(blob), bytearray(nonce)
    destroy_tokens(blob_b, nonce_b)
    assert all(b == 0 for b in blob_b)
    assert all(b == 0 for b in nonce_b)


def test_load_kek_validation(monkeypatch):
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", KEK)
    get_settings.cache_clear()
    assert load_kek() == b"k" * 32

    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", "!!!not-base64!!!")
    get_settings.cache_clear()
    with pytest.raises(DriveCryptoError):
        load_kek()

    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", base64.b64encode(b"short").decode())
    get_settings.cache_clear()
    with pytest.raises(DriveCryptoError):
        load_kek()

    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", "")
    get_settings.cache_clear()
    with pytest.raises(DriveCryptoError):
        load_kek()


# --- exchange error plumbing ---------------------------------------------------------


def test_exchange_error_carries_detail():
    import httpx

    resp = httpx.Response(400, json={"error": "invalid_grant"})
    exc = GoogleExchangeError(resp)
    assert exc.status_code == 400
    assert "invalid_grant" in str(exc)
