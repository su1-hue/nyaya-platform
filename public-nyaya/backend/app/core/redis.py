"""Lazy Redis client — arch §6.8 (``sess:``, ``rl:`` prefixes).

Callers treat Redis as best-effort: every cache/counter operation is
wrapped so a Redis outage degrades to MySQL-only (or in-process)
behaviour instead of failing the request.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from redis import Redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_redis() -> Redis:
    """Shared Redis client (responses decoded; 2 s connect/read timeouts)."""
    return Redis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=2,
        socket_timeout=2,
        decode_responses=True,
    )


@lru_cache(maxsize=1)
def redis_available() -> bool:
    """One-time probe; cached so the hot path never pays a ping cost."""
    try:
        return bool(get_redis().ping())
    except Exception:
        logger.warning("redis unavailable; degrading to in-process behaviour")
        return False


def reset_redis() -> None:
    """Test hook: forget the cached client/probe (e.g. after a URL change)."""
    get_redis.cache_clear()
    redis_available.cache_clear()
