"""Unit tests for F1.4 building blocks: session TTL/labels, login lockout.

Run with: pytest -m "not integration"
"""

from __future__ import annotations

from datetime import timedelta

from app.services.lockout import (
    LOCK_BASE,
    LOCK_CAP,
    MAX_FAILURES,
    MemoryLoginLockout,
    _lock_duration,
    lockout_key,
)
from app.services.sessions import device_label_from_ua, new_session_id, session_ttl

# --- session basics ---------------------------------------------------------


def test_session_ttl_per_role():
    assert session_ttl("citizen") == timedelta(days=30)
    assert session_ttl("lawyer") == timedelta(days=30)
    assert session_ttl("admin") == timedelta(hours=12)


def test_new_session_id_is_256_bit_hex():
    import re

    sid = new_session_id()
    assert re.fullmatch(r"[0-9a-f]{64}", sid)
    assert new_session_id() != sid


def test_device_label_from_ua():
    assert device_label_from_ua(None) == "unknown"
    assert device_label_from_ua("") == "unknown"
    assert device_label_from_ua("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)") == "mobile"
    assert device_label_from_ua("Mozilla/5.0 (Linux; Android 14)") == "mobile"
    assert device_label_from_ua("Mozilla/5.0 (iPad; CPU OS 17_0)") == "tablet"
    assert device_label_from_ua("Mozilla/5.0 (Windows NT 10.0; Win64; x64)") == "desktop"


# --- lockout key ------------------------------------------------------------


def test_lockout_key_deterministic_and_scoped():
    k1 = lockout_key("Priya@Example.com", "203.0.113.7")
    k2 = lockout_key("priya@example.com", "203.0.113.7")
    assert k1 == k2  # email case-insensitive
    assert k1.startswith("rl:login:")
    assert "priya" not in k1  # no PII in the key
    assert lockout_key("priya@example.com", "203.0.113.8") != k1
    assert lockout_key("other@example.com", "203.0.113.7") != k1
    assert lockout_key("priya@example.com", None).startswith("rl:login:")


# --- memory lockout ----------------------------------------------------------


def test_memory_lockout_unlocks_below_threshold():
    lo = MemoryLoginLockout()
    key = lockout_key("a@b.c", "1.2.3.4")
    for _ in range(MAX_FAILURES - 1):
        lo.record_failure(key)
    assert not lo.is_locked(key)


def test_memory_lockout_locks_at_threshold():
    lo = MemoryLoginLockout()
    key = lockout_key("a@b.c", "1.2.3.4")
    for _ in range(MAX_FAILURES):
        lo.record_failure(key)
    assert lo.is_locked(key)


def test_memory_lockout_reset_clears():
    lo = MemoryLoginLockout()
    key = lockout_key("a@b.c", "1.2.3.4")
    for _ in range(MAX_FAILURES):
        lo.record_failure(key)
    assert lo.is_locked(key)
    lo.reset(key)
    assert not lo.is_locked(key)


def test_memory_lockout_failure_while_locked_does_not_extend():
    lo = MemoryLoginLockout()
    key = lockout_key("a@b.c", "1.2.3.4")
    for _ in range(MAX_FAILURES):
        lo.record_failure(key)
    locked_until = lo._states[key].locked_until
    lo.record_failure(key)
    assert lo._states[key].locked_until == locked_until


def test_memory_lockout_progressive_backoff():
    lo = MemoryLoginLockout()
    key = lockout_key("a@b.c", "1.2.3.4")
    for _ in range(MAX_FAILURES):
        lo.record_failure(key)
    first_lock = lo._states[key].locked_until
    assert first_lock - _now() >= LOCK_BASE - timedelta(seconds=5)

    # expire the first lock, then trip it again -> longer window
    lo._states[key].locked_until = _now() - timedelta(seconds=1)
    for _ in range(MAX_FAILURES):
        lo.record_failure(key)
    second_lock = lo._states[key].locked_until
    assert second_lock - _now() >= 2 * LOCK_BASE - timedelta(seconds=5)


def _now():
    from app.services.tokens import utcnow

    return utcnow()


# --- backoff curve ------------------------------------------------------------


def test_lock_duration_curve_capped():
    assert _lock_duration(1) == LOCK_BASE
    assert _lock_duration(2) == 2 * LOCK_BASE
    assert _lock_duration(3) == 4 * LOCK_BASE
    assert _lock_duration(7) == 64 * LOCK_BASE  # 16 h, last value below the cap
    assert _lock_duration(8) == LOCK_CAP  # 15 min * 128 = 32 h would exceed the cap
    assert _lock_duration(100) == LOCK_CAP
