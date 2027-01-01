"""Envelope encryption for Google refresh tokens (arch §9.5).

- The KEK (key-encryption key) lives in deployment secrets
  (``NYAYA_DRIVE_TOKEN_KEK``, base64 of 32 bytes) — never in the repo or DB.
- Each ``drive_connections`` row gets a random 256-bit **DEK** at connect
  time; the refresh token is encrypted with the DEK via AES-256-GCM and the
  DEK is wrapped by the KEK (AES-256-GCM).
- Stored layout of ``refresh_token_enc``::

      dek_nonce (12 B) ‖ wrapped_dek (48 B) ‖ token_ciphertext (len + 16 B tag)

  ``token_nonce`` holds the GCM nonce of the token encryption;
  ``token_key_version`` the KEK version (rotation support, F2.3).

A stolen database row is useless without the KEK (§9.1 security
properties). Destruction on disconnect overwrites the ciphertext (§22.7,
F2.6).
"""

from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

#: Current KEK version (rotation bumps this; F2.3).
KEY_VERSION = 1

_NONCE_SIZE = 12  # GCM standard nonce
_DEK_SIZE = 32  # AES-256
_WRAPPED_DEK_SIZE = _DEK_SIZE + 16  # ciphertext + GCM tag
_MAX_REFRESH_TOKEN_BYTES = 1024 - _NONCE_SIZE - _WRAPPED_DEK_SIZE  # column budget


class DriveCryptoError(ValueError):
    """Malformed key material or ciphertext."""


def load_kek() -> bytes:
    """Decode the KEK from settings (base64, exactly 32 bytes)."""
    raw = get_settings().drive_token_kek
    if not raw:
        raise DriveCryptoError("drive token KEK is not configured")
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception as exc:  # noqa: BLE001 — any decode failure is a misconfiguration
        raise DriveCryptoError("drive token KEK is not valid base64") from exc
    if len(key) != _DEK_SIZE:
        raise DriveCryptoError(f"drive token KEK must be 32 bytes, got {len(key)}")
    return key


def encrypt_refresh_token(plaintext: str, kek: bytes | None = None) -> tuple[bytes, bytes, int]:
    """Encrypt a refresh token under a fresh per-row DEK.

    Returns ``(stored_blob, token_nonce, key_version)`` ready for the
    ``refresh_token_enc`` / ``token_nonce`` / ``token_key_version`` columns.
    """
    key = kek if kek is not None else load_kek()
    if len(plaintext.encode("utf-8")) > _MAX_REFRESH_TOKEN_BYTES:
        raise DriveCryptoError("refresh token exceeds the storage budget")
    dek = os.urandom(_DEK_SIZE)
    dek_nonce = os.urandom(_NONCE_SIZE)
    wrapped_dek = AESGCM(key).encrypt(dek_nonce, dek, None)
    token_nonce = os.urandom(_NONCE_SIZE)
    token_ct = AESGCM(dek).encrypt(token_nonce, plaintext.encode("utf-8"), None)
    return dek_nonce + wrapped_dek + token_ct, token_nonce, KEY_VERSION


def decrypt_refresh_token(
    stored_blob: bytes, token_nonce: bytes, key_version: int, kek: bytes | None = None
) -> str:
    """Inverse of :func:`encrypt_refresh_token`.

    Raises :class:`DriveCryptoError` on any tamper or key mismatch.
    """
    key = kek if kek is not None else load_kek()
    if key_version != KEY_VERSION:
        raise DriveCryptoError(f"unsupported token key version {key_version}")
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


def destroy_tokens(stored_blob: bytearray, token_nonce: bytearray) -> None:
    """Cryptographic erasure in place (§22.7, F2.6)."""
    for i in range(len(stored_blob)):
        stored_blob[i] = 0
    for i in range(len(token_nonce)):
        token_nonce[i] = 0
