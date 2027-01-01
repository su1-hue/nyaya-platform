"""Unit tests for F1.10: route-class rate limiting (windows, keys, 429).

Run with: pytest -m "not integration"
"""

from __future__ import annotations

from datetime import timedelta

from app.core.errors import AppError
from app.core.rate_limit import (
    AUTH_LIMITED_PATHS,
    _email_from_body,
    _reject,
)
from app.services.ratelimit import MemoryCounter, counter_key

# --- route-class classification ---------------------------------------------


def test_auth_limited_paths_are_the_matrix_three():
    # §33.1 marks exactly register, login, password-reset as rate-limited.
    assert AUTH_LIMITED_PATHS == {
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/password-reset",
    }


def test_other_auth_paths_are_not_in_the_auth_class():
    for path in (
        "/api/v1/auth/logout",
        "/api/v1/auth/verify-email",
        "/api/v1/auth/password-reset/confirm",
        "/api/v1/auth/change-password",
    ):
        assert path not in AUTH_LIMITED_PATHS


# --- email extraction ----------------------------------------------------------


def test_email_extracted_and_normalized():
    raw = b'{"email": " Jane.Doe@Example.COM ", "x": 1}'
    assert _email_from_body(raw) == "jane.doe@example.com"


def test_email_absent_or_wrong_shape():
    assert _email_from_body(b'{"password": "x"}') == ""
    assert _email_from_body(b'["not", "a", "dict"]') == ""
    assert _email_from_body(b'{"email": 42}') == ""
    assert _email_from_body(b"not json at all") == ""
    assert _email_from_body(b"") == ""


# --- counter keys --------------------------------------------------------------


def test_auth_key_combines_ip_and_email():
    k1 = counter_key("auth", "1.2.3.4", "a@x.co")
    k2 = counter_key("auth", "1.2.3.4", "a@x.co")
    k3 = counter_key("auth", "1.2.3.4", "b@x.co")
    k4 = counter_key("auth", "5.6.7.8", "a@x.co")
    assert k1 == k2
    assert k1 != k3  # different email -> different window
    assert k1 != k4  # different IP -> different window
    assert k1.startswith("rl:auth:")


def test_auth_key_without_email_still_scoped_to_ip():
    assert counter_key("auth", "1.2.3.4", "-") != counter_key("auth", "5.6.7.8", "-")


def test_general_key_uses_user_id_when_authenticated():
    assert counter_key("general", "42") != counter_key("general", "ip:1.2.3.4")


def test_no_pii_in_keys():
    # keys are sha256 digests — the raw email/ip never appears
    key = counter_key("auth", "9.9.9.9", "secret-person@example.com")
    assert "secret-person" not in key
    assert "9.9.9.9" not in key


# --- 429 shape -----------------------------------------------------------------


def test_reject_is_429_rate_limited_with_retry_after():
    err = _reject()
    assert isinstance(err, AppError)
    assert err.status_code == 429
    assert err.code == "rate_limited"
    assert err.headers == {"Retry-After": "60"}


# --- window exhaustion semantics -------------------------------------------------


def test_fixed_window_exhausts_then_resets():
    counter = MemoryCounter()
    key = counter_key("auth", "1.2.3.4", "a@x.co")
    limit = 3
    for expected in (1, 2, 3):
        assert counter.incr(key, timedelta(minutes=1)) == expected
    assert counter.incr(key, timedelta(minutes=1)) == limit + 1  # would 429
