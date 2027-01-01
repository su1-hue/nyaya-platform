"""OAuth flow state — per-flow CSRF ``state`` (arch §9.1).

Each ``POST /drive/connect`` mints a 256-bit ``state`` and stores a JSON
blob binding it to the pending connection, user, requested scope level,
and PKCE code verifier. The callback consumes it exactly once (GETDEL)
within its 10-minute TTL.

Keys live under the ``dr:`` prefix (G-14 — §6.8's prefix list predates
the Phase 2 drive domain). Redis when available, in-process dict
otherwise (dev/test fallback, same pattern as login lockout).
"""

from __future__ import annotations

import secrets
import time
from functools import lru_cache
from typing import Protocol

from app.core.redis import get_redis, redis_available

#: §9.1: state is single-use with a 10-minute TTL.
STATE_TTL_SECONDS = 600


def new_state() -> str:
    """256-bit hex CSRF token, one per OAuth flow."""
    return secrets.token_hex(32)


class StateStore(Protocol):
    def put(self, state: str, blob: str, ttl_seconds: int) -> None: ...

    def consume(self, state: str) -> str | None:
        """Atomically fetch-and-delete; None when absent/expired/used."""
        ...


class RedisStateStore:
    """``dr:state:<state>`` (G-14); GETDEL makes consumption single-use."""

    def put(self, state: str, blob: str, ttl_seconds: int) -> None:
        get_redis().setex(f"dr:state:{state}", ttl_seconds, blob)

    def consume(self, state: str) -> str | None:
        raw = get_redis().getdel(f"dr:state:{state}")
        return raw.decode("utf-8") if isinstance(raw, bytes) else raw


class MemoryStateStore:
    """In-process fallback (dev/test) — same single-use semantics."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[float, str]] = {}

    def put(self, state: str, blob: str, ttl_seconds: int) -> None:
        self._entries[state] = (time.monotonic() + ttl_seconds, blob)

    def consume(self, state: str) -> str | None:
        entry = self._entries.pop(state, None)
        if entry is None:
            return None
        expires_at, blob = entry
        if time.monotonic() > expires_at:
            return None
        return blob


@lru_cache(maxsize=1)
def get_state_store() -> StateStore:
    return RedisStateStore() if redis_available() else MemoryStateStore()


def reset_state_store() -> None:
    """Test hook: forget the cached store (e.g. after a Redis URL change)."""
    get_state_store.cache_clear()


# --- scope levels (arch §9.2) -------------------------------------------------

#: Requested scope per scope_level. ``openid`` is an implementation
#: necessity: the ``sub`` claim of the id_token is the stable
#: ``google_subject`` identity (§8.3.1 unique key).
_SCOPES_BY_LEVEL: dict[str, list[str]] = {
    "drive.file": ["openid", "https://www.googleapis.com/auth/drive.file"],
    "drive.readonly": ["openid", "https://www.googleapis.com/auth/drive.readonly"],
}

#: Request scope_level -> drive_connections.scope_level ENUM value.
SCOPE_LEVEL_DB_VALUES: dict[str, str] = {
    "drive.file": "app_scoped",
    "drive.readonly": "read_only_import",
}


def scopes_for_level(scope_level: str) -> list[str]:
    """Google scopes to request for a scope_level (see module notes)."""
    return list(_SCOPES_BY_LEVEL[scope_level])


def scope_level_for_request(scope_level: str) -> str:
    """Map the API scope_level onto the DB ENUM value."""
    return SCOPE_LEVEL_DB_VALUES[scope_level]
