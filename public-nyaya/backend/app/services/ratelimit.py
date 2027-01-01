"""Redis-backed counters for rate limiting — arch §6.8 (``rl:`` prefix).

F1.5 uses this for password-reset issuance (3/hour/user, §8.1.6); the
general endpoint limiter (F1.10) builds on the same primitives.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import timedelta
from typing import Protocol

from app.core.redis import get_redis, redis_available

logger = logging.getLogger(__name__)


def counter_key(prefix: str, *parts: str) -> str:
    """Redis key for a counter — hashed, no PII in the key."""
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()
    return f"rl:{prefix}:{digest}"


class Counter(Protocol):
    def incr(self, key: str, ttl: timedelta) -> int:
        """Increment (creating the key with ``ttl`` on first use); return the new count."""
        ...


class MemoryCounter:
    """In-process fallback (single replica; dev and tests)."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._expiry: dict[str, float] = {}

    def incr(self, key: str, ttl: timedelta) -> int:
        now = time.monotonic()
        expiry = self._expiry.get(key)
        if expiry is None or expiry <= now:
            self._counts[key] = 0
            self._expiry[key] = now + ttl.total_seconds()
        self._counts[key] += 1
        return self._counts[key]


class RedisCounter:
    """Redis INCR + EXPIRE; failures degrade to a no-op count of 0."""

    def incr(self, key: str, ttl: timedelta) -> int:
        try:
            pipe = get_redis().pipeline()
            pipe.incr(key)
            pipe.expire(key, max(1, int(ttl.total_seconds())))
            count, _ = pipe.execute()
            return int(count)
        except Exception:
            logger.warning("counter incr failed; allowing the request", exc_info=True)
            return 0


def get_counter() -> Counter:
    return RedisCounter() if redis_available() else MemoryCounter()
