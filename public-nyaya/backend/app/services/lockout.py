"""Login brute-force lockout — arch §22.2.

5 failures -> 15-minute lock per (email, IP), with progressive backoff
(15 min, 30 min, 1 h, 2 h, capped at 24 h on repeated lockouts).

State lives in Redis under ``rl:login:*`` when Redis is available;
otherwise an in-process dict (dev/test fallback — the architecture
assumes Redis, §6.8).
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Protocol

from app.core.redis import get_redis, redis_available
from app.services.tokens import utcnow

logger = logging.getLogger(__name__)

MAX_FAILURES = 5
LOCK_BASE = timedelta(minutes=15)
LOCK_CAP = timedelta(hours=24)
_COUNTER_TTL = timedelta(minutes=15)


def lockout_key(email: str, ip: str | None) -> str:
    """Redis key for one (email, IP) pair — hashed, no PII in the key."""
    digest = hashlib.sha256(f"login-lockout|{email.lower()}|{ip or '-'}".encode()).hexdigest()
    return f"rl:login:{digest}"


def _lock_duration(locks: int) -> timedelta:
    """Progressive backoff: 15 min * 2^(n-1), capped at 24 h."""
    factor = 2 ** min(max(locks - 1, 0), 8)
    return min(LOCK_BASE * factor, LOCK_CAP)


@dataclass(slots=True)
class _State:
    failures: int = 0
    locks: int = 0
    locked_until: datetime | None = None


class LoginLockout(Protocol):
    def is_locked(self, key: str) -> bool: ...

    def record_failure(self, key: str) -> None: ...

    def reset(self, key: str) -> None: ...


class MemoryLoginLockout:
    """In-process fallback (single replica; dev and tests)."""

    def __init__(self) -> None:
        self._states: dict[str, _State] = {}

    def is_locked(self, key: str) -> bool:
        state = self._states.get(key)
        return bool(state and state.locked_until and state.locked_until > utcnow())

    def record_failure(self, key: str) -> None:
        state = self._states.setdefault(key, _State())
        if state.locked_until and state.locked_until > utcnow():
            return  # already locked; keep the lock as-is
        state.failures += 1
        if state.failures >= MAX_FAILURES:
            state.locks += 1
            state.locked_until = utcnow() + _lock_duration(state.locks)
            state.failures = 0

    def reset(self, key: str) -> None:
        self._states.pop(key, None)


class RedisLoginLockout:
    """Redis-backed counter (``rl:login:*``); failures degrade to no-op."""

    def _read(self, key: str) -> _State:
        raw = get_redis().get(key)
        if raw is None:
            return _State()
        data = json.loads(raw)
        locked = data.get("locked_until")
        return _State(
            failures=data.get("failures", 0),
            locks=data.get("locks", 0),
            locked_until=datetime.fromisoformat(locked) if locked else None,
        )

    def _write(self, key: str, state: _State) -> None:
        ttl = _COUNTER_TTL
        if state.locked_until and state.locked_until > utcnow():
            ttl = state.locked_until - utcnow()
        get_redis().set(
            key,
            json.dumps(
                {
                    "failures": state.failures,
                    "locks": state.locks,
                    "locked_until": state.locked_until.isoformat()
                    if state.locked_until
                    else None,
                }
            ),
            ex=max(1, int(ttl.total_seconds())),
        )

    def is_locked(self, key: str) -> bool:
        try:
            state = self._read(key)
            return bool(state.locked_until and state.locked_until > utcnow())
        except Exception:
            logger.warning("lockout read failed; treating as unlocked", exc_info=True)
            return False

    def record_failure(self, key: str) -> None:
        # Read-modify-write: under concurrent failures the lock may trip
        # a hair early/late — acceptable at launch scale (§23).
        try:
            state = self._read(key)
            if state.locked_until and state.locked_until > utcnow():
                return
            state.failures += 1
            if state.failures >= MAX_FAILURES:
                state.locks += 1
                state.locked_until = utcnow() + _lock_duration(state.locks)
                state.failures = 0
            self._write(key, state)
        except Exception:
            logger.warning("lockout write failed", exc_info=True)

    def reset(self, key: str) -> None:
        try:
            get_redis().delete(key)
        except Exception:
            logger.warning("lockout reset failed", exc_info=True)


@lru_cache(maxsize=1)
def get_login_lockout() -> LoginLockout:
    return RedisLoginLockout() if redis_available() else MemoryLoginLockout()


def reset_lockout_backend() -> None:
    """Test hook: re-probe Redis (e.g. after the URL changes)."""
    get_login_lockout.cache_clear()
