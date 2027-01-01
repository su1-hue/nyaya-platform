"""Unit tests for F1.5 building blocks: reset email, counter, schemas.

Run with: pytest -m "not integration"
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.schemas.auth import (
    ChangePasswordRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
)
from app.services.email import reset_password_email
from app.services.ratelimit import MemoryCounter, counter_key

# --- reset email ------------------------------------------------------------


def test_reset_email_contains_single_use_link():
    msg = reset_password_email("priya@example.com", "ab" * 32, "https://nyaya.example.com/")
    assert msg.to == "priya@example.com"
    assert "https://nyaya.example.com/auth/reset?token=" + "ab" * 32 in msg.html
    assert "30 minutes" in msg.text
    assert msg.tags == ("password_reset",)


def test_reset_email_strips_trailing_slash_from_base():
    msg = reset_password_email("a@b.co", "c" * 64, "https://nyaya.example.com")
    assert "https://nyaya.example.com/auth/reset?token=" in msg.html


# --- counter ----------------------------------------------------------------


def test_counter_key_is_hashed_and_scoped():
    key = counter_key("reset", "Priya@Example.com")
    assert key.startswith("rl:reset:")
    assert len(key) == len("rl:reset:") + 64  # sha-256 hex
    # deterministic
    assert key == counter_key("reset", "Priya@Example.com")
    # different prefix or part -> different key
    assert key != counter_key("login", "Priya@Example.com")
    assert key != counter_key("reset", "other@example.com")
    # no raw PII in the key
    assert "priya" not in key.lower().split(":")[-1]


def test_memory_counter_increments_within_window():
    counter = MemoryCounter()
    key = counter_key("reset", "x@example.com")
    assert counter.incr(key, timedelta(hours=1)) == 1
    assert counter.incr(key, timedelta(hours=1)) == 2
    assert counter.incr(key, timedelta(hours=1)) == 3


def test_memory_counter_window_resets(monkeypatch):
    import time

    counter = MemoryCounter()
    key = counter_key("reset", "x@example.com")
    counter.incr(key, timedelta(hours=1))
    counter.incr(key, timedelta(hours=1))
    # advance the monotonic clock past the window
    original = time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: original() + 3600)
    assert counter.incr(key, timedelta(hours=1)) == 1


def test_memory_counter_keys_are_independent():
    counter = MemoryCounter()
    a = counter_key("reset", "a@example.com")
    b = counter_key("reset", "b@example.com")
    counter.incr(a, timedelta(hours=1))
    counter.incr(a, timedelta(hours=1))
    assert counter.incr(b, timedelta(hours=1)) == 1


# --- schemas ----------------------------------------------------------------


def test_reset_request_requires_valid_email():
    PasswordResetRequest(email="someone@example.com")
    with pytest.raises(ValidationError):
        PasswordResetRequest(email="not-an-email")


def test_confirm_request_rejects_short_password():
    PasswordResetConfirmRequest(token="t", new_password="long-enough-pass")
    with pytest.raises(ValidationError):
        PasswordResetConfirmRequest(token="t", new_password="short")
    with pytest.raises(ValidationError):
        PasswordResetConfirmRequest(token="", new_password="long-enough-pass")


def test_change_password_request_bounds():
    ChangePasswordRequest(current_password="x", new_password="long-enough-pass")
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password="x", new_password="short")
