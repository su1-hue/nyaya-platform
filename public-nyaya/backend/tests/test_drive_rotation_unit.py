"""Unit tests for F2.3: multi-version KEKs, version selection, DEK re-wrap.

Pure in-memory fakes only (no Redis/MySQL). Run with: pytest -m "not integration"
"""

from __future__ import annotations

import base64
import os

import pytest

from app.core.config import get_settings
from app.services.drive_crypto import (
    DriveCryptoError,
    current_key_version,
    decrypt_refresh_token,
    encrypt_refresh_token,
    load_kek,
    load_keks,
    rewrap_blob,
)

KEK1 = base64.b64encode(b"a" * 32).decode("ascii")
KEK2 = base64.b64encode(b"b" * 32).decode("ascii")
KEK3 = base64.b64encode(b"c" * 32).decode("ascii")
TOKEN = "1//unit-rotation-secret"


@pytest.fixture(autouse=True)
def _clean_settings(monkeypatch):
    """Start each test with a single KEK at version 1; restore the cache after."""
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", KEK1)
    monkeypatch.delenv("NYAYA_DRIVE_TOKEN_KEY_VERSION", raising=False)
    for name in list(os.environ):
        if name.startswith("NYAYA_DRIVE_TOKEN_KEK_V"):
            monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _set_rotation(current_b64: str, current_version: int, archived: dict[int, str], monkeypatch):
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEY_VERSION", str(current_version))
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEK", current_b64)
    for version, b64 in archived.items():
        monkeypatch.setenv(f"NYAYA_DRIVE_TOKEN_KEK_V{version}", b64)
    get_settings.cache_clear()


# --- load_keks / version selection ----------------------------------------------------


def test_load_keks_single_version():
    assert current_key_version() == 1
    assert load_keks() == {1: b"a" * 32}


def test_load_keks_with_archived(monkeypatch):
    _set_rotation(KEK2, 2, {1: KEK1}, monkeypatch)
    assert current_key_version() == 2
    assert load_keks() == {1: b"a" * 32, 2: b"b" * 32}


def test_load_keks_chained_archives(monkeypatch):
    _set_rotation(KEK3, 3, {1: KEK1, 2: KEK2}, monkeypatch)
    assert load_keks() == {1: b"a" * 32, 2: b"b" * 32, 3: b"c" * 32}


def test_load_keks_rejects_bad_base64_archived(monkeypatch):
    _set_rotation(KEK2, 2, {1: "!!!nope!!!"}, monkeypatch)
    with pytest.raises(DriveCryptoError, match="valid base64"):
        load_keks()


def test_load_keks_rejects_wrong_size_archived(monkeypatch):
    _set_rotation(KEK2, 2, {1: base64.b64encode(b"short").decode()}, monkeypatch)
    with pytest.raises(DriveCryptoError, match="32 bytes"):
        load_keks()


def test_load_keks_rejects_archived_version_not_below_current(monkeypatch):
    _set_rotation(KEK2, 2, {2: KEK1}, monkeypatch)
    with pytest.raises(DriveCryptoError, match="below the current version"):
        load_keks()


def test_load_kek_missing_version_raises(monkeypatch):
    _set_rotation(KEK2, 2, {}, monkeypatch)
    with pytest.raises(DriveCryptoError, match="version 1"):
        load_kek(1)


def test_current_key_version_rejects_zero(monkeypatch):
    monkeypatch.setenv("NYAYA_DRIVE_TOKEN_KEY_VERSION", "0")
    get_settings.cache_clear()
    with pytest.raises(DriveCryptoError, match=">= 1"):
        current_key_version()


# --- encrypt/decrypt honour the configured version ------------------------------------


def test_encrypt_uses_configured_version(monkeypatch):
    _set_rotation(KEK2, 2, {1: KEK1}, monkeypatch)
    blob, nonce, version = encrypt_refresh_token(TOKEN)
    assert version == 2
    assert decrypt_refresh_token(blob, nonce, version) == TOKEN


def test_decrypt_selects_kek_by_stored_version(monkeypatch):
    blob, nonce, version = encrypt_refresh_token(TOKEN, key_version=1)
    assert version == 1
    _set_rotation(KEK2, 2, {1: KEK1}, monkeypatch)
    # row still on v1 decrypts with the archived KEK — no re-wrap needed to read
    assert decrypt_refresh_token(blob, nonce, version) == TOKEN


# --- rewrap_blob (§9.5 rotation primitive) ---------------------------------------------


def test_rewrap_blob_round_trip(monkeypatch):
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    keks = {1: b"a" * 32, 2: b"b" * 32}
    new_blob, plaintext = rewrap_blob(blob, nonce, 1, 2, keks)
    assert plaintext == TOKEN

    # token layer untouched: same token ciphertext, same token nonce
    assert new_blob[60:] == blob[60:]
    # DEK layer re-wrapped: different nonce + wrapped DEK
    assert new_blob[:60] != blob[:60]
    assert decrypt_refresh_token(new_blob, nonce, 2, kek=keks[2]) == TOKEN
    # the old KEK can no longer unwrap the DEK
    with pytest.raises(DriveCryptoError):
        decrypt_refresh_token(new_blob, nonce, 2, kek=keks[1])


def test_rewrap_blob_chained(monkeypatch):
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    keks = {1: b"a" * 32, 2: b"b" * 32, 3: b"c" * 32}
    blob2, pt2 = rewrap_blob(blob, nonce, 1, 2, keks)
    assert pt2 == TOKEN
    blob3, pt3 = rewrap_blob(blob2, nonce, 2, 3, keks)
    assert pt3 == TOKEN
    assert blob3[60:] == blob[60:]
    assert decrypt_refresh_token(blob3, nonce, 3, kek=keks[3]) == TOKEN


def test_rewrap_blob_same_version_raises():
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    with pytest.raises(DriveCryptoError, match="already at the target"):
        rewrap_blob(blob, nonce, 1, 1, {1: b"a" * 32})


def test_rewrap_blob_missing_old_kek_raises():
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    with pytest.raises(DriveCryptoError, match="version 1"):
        rewrap_blob(blob, nonce, 1, 2, {2: b"b" * 32})


def test_rewrap_blob_missing_new_kek_raises():
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    with pytest.raises(DriveCryptoError, match="version 2"):
        rewrap_blob(blob, nonce, 1, 2, {1: b"a" * 32})


def test_rewrap_blob_tampered_raises():
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    tampered = bytearray(blob)
    tampered[5] ^= 0xFF  # inside the wrapped DEK
    with pytest.raises(DriveCryptoError, match="cannot unwrap"):
        rewrap_blob(bytes(tampered), nonce, 1, 2, {1: b"a" * 32, 2: b"b" * 32})


def test_rewrap_blob_truncated_raises():
    blob, nonce, _ = encrypt_refresh_token(TOKEN, key_version=1)
    with pytest.raises(DriveCryptoError, match="malformed"):
        rewrap_blob(blob[:20], nonce, 1, 2, {1: b"a" * 32, 2: b"b" * 32})
