"""Unit tests for F1.2 building blocks: Argon2id, tokens, T&C validation.

Run with: pytest -m "not integration"
"""

from __future__ import annotations

import hashlib
import re

import pytest
from pydantic import ValidationError

from app.core.errors import AppError, success_envelope
from app.modules.auth import _derive_full_name, _validate_registration
from app.schemas.auth import RegisterRequest
from app.services.audit import hash_ip
from app.services.password import (
    UnsupportedHashError,
    WrongPasswordError,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.services.tokens import TOKEN_BYTES, generate_token, hash_token

TERMS = "2026.12.29-1"


def _payload(**overrides) -> RegisterRequest:
    base = dict(
        email="priya@example.com",
        password="correct-horse-battery",
        language="ta",
        role="citizen",
        terms_version_accepted=TERMS,
        consents=[{"purpose": "platform_terms", "granted": True}],
    )
    base.update(overrides)
    return RegisterRequest(**base)


# --- password hashing -------------------------------------------------------


def test_hash_and_verify_roundtrip():
    stored = hash_password("s3cret-pass")
    verify_password("s3cret-pass", stored)  # no raise


def test_wrong_password_raises():
    stored = hash_password("s3cret-pass")
    with pytest.raises(WrongPasswordError):
        verify_password("wrong-pass", stored)


def test_malformed_hash_raises_unsupported():
    with pytest.raises(UnsupportedHashError):
        verify_password("anything", "not-an-argon2-hash")


def test_argon2id_parameters_pinned_to_arch_22_2():
    """memory 19 MiB (19456 KiB), iterations 2, parallelism 1, type id."""
    stored = hash_password("x")
    assert stored.startswith("$argon2id$")
    assert "m=19456,t=2,p=1" in stored
    assert not needs_rehash(stored)


def test_two_hashes_of_same_password_differ():
    assert hash_password("same") != hash_password("same")


# --- tokens -----------------------------------------------------------------


def test_token_is_256_bit_hex():
    token = generate_token()
    assert re.fullmatch(r"[0-9a-f]{64}", token)
    assert len(token) == TOKEN_BYTES * 2


def test_tokens_are_unique():
    assert generate_token() != generate_token()


def test_hash_token_is_sha256():
    token = generate_token()
    assert hash_token(token) == hashlib.sha256(token.encode()).hexdigest()


# --- T&C + consent validation -----------------------------------------------


def test_valid_registration_passes():
    _validate_registration(_payload(), TERMS)  # no raise


def test_outdated_terms_rejected():
    payload = _payload(terms_version_accepted="2020.01.01-1")
    with pytest.raises(AppError) as exc_info:
        _validate_registration(payload, TERMS)
    assert exc_info.value.code == "auth.terms_outdated"
    assert exc_info.value.status_code == 422
    assert exc_info.value.details == {"current_terms_version": TERMS}


def test_missing_platform_terms_consent_rejected():
    payload = _payload(consents=[{"purpose": "ai_processing", "granted": True}])
    with pytest.raises(AppError) as exc_info:
        _validate_registration(payload, TERMS)
    assert exc_info.value.code == "auth.consent_required"


def test_ungranted_platform_terms_rejected():
    payload = _payload(consents=[{"purpose": "platform_terms", "granted": False}])
    with pytest.raises(AppError) as exc_info:
        _validate_registration(payload, TERMS)
    assert exc_info.value.code == "auth.consent_required"


# --- request schema ----------------------------------------------------------


def test_schema_rejects_short_password():
    with pytest.raises(ValidationError):
        _payload(password="short")


def test_schema_rejects_bad_email():
    with pytest.raises(ValidationError):
        _payload(email="not-an-email")


def test_schema_rejects_admin_role():
    with pytest.raises(ValidationError):
        _payload(role="admin")


def test_schema_rejects_unknown_consent_purpose():
    with pytest.raises(ValidationError):
        _payload(consents=[{"purpose": "account_and_data", "granted": True}])


# --- helpers -----------------------------------------------------------------


def test_derive_full_name_from_email_local_part():
    assert _derive_full_name("priya.kumar@example.com") == "Priya Kumar"
    assert _derive_full_name("john_doe+tag@example.com") == "John Doe Tag"
    assert _derive_full_name("a@example.com") == "A"


def test_derive_full_name_fallback():
    assert _derive_full_name("...@example.com") == "User"


def test_hash_ip_is_deterministic_and_not_the_raw_ip():
    h1 = hash_ip("203.0.113.7")
    h2 = hash_ip("203.0.113.7")
    assert h1 == h2
    assert h1 != "203.0.113.7"
    assert re.fullmatch(r"[0-9a-f]{64}", h1)
    assert hash_ip(None) is None


def test_success_envelope_shape():
    assert success_envelope({"a": 1}, "req_1") == {
        "data": {"a": 1},
        "meta": {"request_id": "req_1"},
        "error": None,
    }
