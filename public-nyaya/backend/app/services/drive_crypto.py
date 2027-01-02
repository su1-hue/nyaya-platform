"""Envelope encryption for Google refresh tokens (arch §9.5).

- The KEK (key-encryption key) lives in deployment secrets
  (``NYAYA_DRIVE_TOKEN_KEK``, base64 of 32 bytes) — never in the repo or DB.
- Each ``drive_connections`` row gets a random 256-bit **DEK** at connect
  time; the refresh token is encrypted with the DEK via AES-256-GCM and the
  DEK is wrapped by the KEK (AES-256-GCM).
- Stored layout of ``refresh_token_enc``::

      dek_nonce (12 B) ‖ wrapped_dek (48 B) ‖ token_ciphertext (len + 16 B tag)

  ``token_nonce`` holds the GCM nonce of the token encryption;
  ``token_key_version`` the KEK version that wrapped the DEK.

**Rotation (§9.5, F2.3):** the current version comes from
``NYAYA_DRIVE_TOKEN_KEY_VERSION`` (default 1). When the operator publishes a
new KEK they bump that variable and archive the old key as
``NYAYA_DRIVE_TOKEN_KEK_V<n>``; :func:`rewrap_blob` (driven by the
``drive_rotate_tokens`` beat task) then re-wraps each row's DEK under the new
KEK in batches, leaving the token ciphertext untouched.

A stolen database row is useless without the KEK (§9.1 security
properties). Destruction on disconnect overwrites the ciphertext (§22.7,
F2.6).
"""

from __future__ import annotations

import base64
import os
import re

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

#: Version used when ``NYAYA_DRIVE_TOKEN_KEY_VERSION`` is unset.
DEFAULT_KEY_VERSION = 1

_NONCE_SIZE = 12  # GCM standard nonce
_DEK_SIZE = 32  # AES-256
_WRAPPED_DEK_SIZE = _DEK_SIZE + 16  # ciphertext + GCM tag
_MAX_REFRESH_TOKEN_BYTES = 1024 - _NONCE_SIZE - _WRAPPED_DEK_SIZE  # column budget
_ARCHIVED_KEK_ENV = re.compile(r"^NYAYA_DRIVE_TOKEN_KEK_V(\d+)$")


class DriveCryptoError(ValueError):
    """Malformed key material or ciphertext."""


def _decode_kek(raw: str, what: str) -> bytes:
    if not raw:
        raise DriveCryptoError(f"{what} is not configured")
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception as exc:  # noqa: BLE001 — any decode failure is a misconfiguration
        raise DriveCryptoError(f"{what} is not valid base64") from exc
    if len(key) != _DEK_SIZE:
        raise DriveCryptoError(f"{what} must be 32 bytes, got {len(key)}")
    return key


def current_key_version() -> int:
    """KEK version the deployment is currently issuing (≥ 1)."""
    version = get_settings().drive_token_key_version
    if version < DEFAULT_KEY_VERSION:
        raise DriveCryptoError("drive token key version must be >= 1")
    return version


def load_keks() -> dict[int, bytes]:
    """All configured KEKs: the current one plus archived versions.

    Current: ``NYAYA_DRIVE_TOKEN_KEK`` under ``current_key_version()``.
    Archived: ``NYAYA_DRIVE_TOKEN_KEK_V<n>`` for n < current (kept only
    until every row has been re-wrapped; §9.5).
    """
    settings = get_settings()
    current = current_key_version()
    keks: dict[int, bytes] = {
        current: _decode_kek(settings.drive_token_kek, "drive token KEK")
    }
    for name, raw in os.environ.items():
        match = _ARCHIVED_KEK_ENV.match(name)
        if not match:
            continue
        version = int(match.group(1))
        if version >= current:
            raise DriveCryptoError(
                f"archived KEK version {version} must be below the current version {current}"
            )
        keks[version] = _decode_kek(raw, f"archived drive token KEK V{version}")
    return keks


def load_kek(version: int | None = None) -> bytes:
    """The KEK for ``version`` (default: current). Raises if not configured."""
    keks = load_keks()
    target = version if version is not None else current_key_version()
    if target not in keks:
        raise DriveCryptoError(f"drive token KEK for version {target} is not configured")
    return keks[target]


def encrypt_refresh_token(
    plaintext: str, kek: bytes | None = None, key_version: int | None = None
) -> tuple[bytes, bytes, int]:
    """Encrypt a refresh token under a fresh per-row DEK.

    Returns ``(stored_blob, token_nonce, key_version)`` ready for the
    ``refresh_token_enc`` / ``token_nonce`` / ``token_key_version`` columns.
    """
    version = key_version if key_version is not None else current_key_version()
    key = kek if kek is not None else load_kek(version)
    if len(plaintext.encode("utf-8")) > _MAX_REFRESH_TOKEN_BYTES:
        raise DriveCryptoError("refresh token exceeds the storage budget")
    dek = os.urandom(_DEK_SIZE)
    dek_nonce = os.urandom(_NONCE_SIZE)
    wrapped_dek = AESGCM(key).encrypt(dek_nonce, dek, None)
    token_nonce = os.urandom(_NONCE_SIZE)
    token_ct = AESGCM(dek).encrypt(token_nonce, plaintext.encode("utf-8"), None)
    return dek_nonce + wrapped_dek + token_ct, token_nonce, version


def decrypt_refresh_token(
    stored_blob: bytes, token_nonce: bytes, key_version: int, kek: bytes | None = None
) -> str:
    """Inverse of :func:`encrypt_refresh_token`.

    ``key_version`` selects the KEK (from :func:`load_keks`) unless ``kek``
    is supplied explicitly. Raises :class:`DriveCryptoError` on any tamper,
    key mismatch, or unconfigured version.
    """
    key = kek if kek is not None else load_kek(key_version)
    if len(stored_blob) < _NONCE_SIZE + _WRAPPED_DEK_SIZE + 16:
        raise DriveCryptoError("malformed token blob")
    dek_nonce, wrapped_dek, token_ct = (
        stored_blob[:_NONCE_SIZE],
        stored_blob[_NONCE_SIZE : _NONCE_SIZE + _WRAPPED_DEK_SIZE],
        stored_blob[_NONCE_SIZE + _WRAPPED_DEK_SIZE :],
    )
    try:
        dek = AESGCM(key).decrypt(dek_nonce, wrapped_dek, None)
        plaintext = AESGCM(dek).decrypt(token_nonce, token_ct, None)
    except InvalidTag as exc:
        raise DriveCryptoError("token decryption failed (tampered or wrong KEK)") from exc
    return plaintext.decode("utf-8")


def rewrap_blob(
    stored_blob: bytes,
    token_nonce: bytes,
    old_version: int,
    new_version: int,
    keks: dict[int, bytes],
) -> tuple[bytes, str]:
    """Re-wrap a row's DEK from ``old_version`` to ``new_version`` (§9.5).

    Unwraps the DEK with the old KEK, verifies the token decrypts (proving
    the old layer is intact), re-wraps the *same* DEK under the new KEK with
    a fresh nonce, and verifies the new wrapping round-trips. The token
    ciphertext and ``token_nonce`` are untouched.

    Returns ``(new_blob, plaintext)`` — callers should compare
    ``plaintext`` with the expected refresh token.
    """
    if old_version == new_version:
        raise DriveCryptoError("row is already at the target key version")
    if old_version not in keks:
        raise DriveCryptoError(f"KEK for version {old_version} is not configured")
    if new_version not in keks:
        raise DriveCryptoError(f"KEK for version {new_version} is not configured")
    if len(stored_blob) < _NONCE_SIZE + _WRAPPED_DEK_SIZE + 16:
        raise DriveCryptoError("malformed token blob")
    dek_nonce = stored_blob[:_NONCE_SIZE]
    wrapped_dek = stored_blob[_NONCE_SIZE : _NONCE_SIZE + _WRAPPED_DEK_SIZE]
    token_ct = stored_blob[_NONCE_SIZE + _WRAPPED_DEK_SIZE :]
    try:
        dek = AESGCM(keks[old_version]).decrypt(dek_nonce, wrapped_dek, None)
        plaintext = AESGCM(dek).decrypt(token_nonce, token_ct, None).decode("utf-8")
    except InvalidTag as exc:
        raise DriveCryptoError("cannot unwrap old DEK (tampered or wrong KEK)") from exc

    new_dek_nonce = os.urandom(_NONCE_SIZE)
    new_wrapped_dek = AESGCM(keks[new_version]).encrypt(new_dek_nonce, dek, None)
    if AESGCM(keks[new_version]).decrypt(new_dek_nonce, new_wrapped_dek, None) != dek:
        raise DriveCryptoError("re-wrap verification failed")
    return new_dek_nonce + new_wrapped_dek + token_ct, plaintext


def destroy_tokens(stored_blob: bytearray, token_nonce: bytearray) -> None:
    """Cryptographic erasure in place (§22.7, F2.6)."""
    for i in range(len(stored_blob)):
        stored_blob[i] = 0
    for i in range(len(token_nonce)):
        token_nonce[i] = 0
