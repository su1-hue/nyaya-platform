"""Endpoint rate limiting — arch §23.3 (route-class windows, 429 + Retry-After).

Route classes in Phase 1 scope:

- **auth** (10/min per IP+email): the three §33.1 endpoints marked
  rate-limited — register, login, password-reset.
- **general** (300/min per user, per IP when unauthenticated): every
  other ``/api/v1`` request.

Windows are fixed one-minute Redis counters (``rl:`` prefix, §6.8) built
on the F1.5 primitives — the counter's TTL *is* the window. Later phases
add their classes here (AI chat 20/min, uploads 20/hour, admin 600/min).
Limits are env-configurable (``NYAYA_AUTH_RATE_LIMIT_PER_MIN`` /
``NYAYA_GENERAL_RATE_LIMIT_PER_MIN``) so tests can exhaust small quotas.

Enforced as an app-level dependency in ``create_app`` — it runs before
endpoint dependencies (i.e. before session auth) and only for
``/api/v1`` paths.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import AppError
from app.services.ratelimit import counter_key, get_counter

logger = logging.getLogger(__name__)

_WINDOW = timedelta(minutes=1)

# §33.1 marks exactly these auth endpoints rate-limited (IP+email).
AUTH_LIMITED_PATHS = frozenset(
    {
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/password-reset",
    }
)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "-"


def _email_from_body(raw: bytes) -> str:
    """Lower-cased ``email`` from a JSON body, or "" (never raises)."""
    try:
        data: Any = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return ""
    if isinstance(data, dict):
        email = data.get("email")
        if isinstance(email, str):
            return email.strip().lower()
    return ""


def _user_id_from_session(request: Request) -> int | None:
    """Best-effort attribution for the general limiter (rare path: no cookie)."""
    session_id = request.cookies.get(get_settings().session_cookie_name)
    if not session_id:
        return None
    try:
        from app.db.session import get_session_factory
        from app.services.sessions import resolve_session

        with get_session_factory()() as db:
            info = resolve_session(db, session_id)
    except Exception:  # noqa: BLE001 — attribution must never break the request
        return None
    return info.user_id if info is not None else None


def _reject() -> AppError:
    # Retry-After = full window: a valid upper bound on the wait.
    return AppError(
        "rate_limited",
        "Too many requests; please slow down.",
        status_code=429,
        headers={"Retry-After": str(int(_WINDOW.total_seconds()))},
    )


async def rate_limit_dependency(request: Request) -> None:
    """App-level dependency enforcing the route-class windows (arch §23.3)."""
    path = request.url.path
    if not path.startswith("/api/v1"):
        return

    settings = get_settings()
    counter = get_counter()
    ip = _client_ip(request)

    if path in AUTH_LIMITED_PATHS:
        email = _email_from_body(await request.body())
        count = counter.incr(counter_key("auth", ip, email or "-"), _WINDOW)
        if count > settings.auth_rate_limit_per_min:
            logger.warning("rate limit (auth) exceeded: ip=%s email=%s", ip, email or "-")
            raise _reject()

    user_id = _user_id_from_session(request)
    key_part = str(user_id) if user_id is not None else f"ip:{ip}"
    count = counter.incr(counter_key("general", key_part), _WINDOW)
    if count > settings.general_rate_limit_per_min:
        logger.warning("rate limit (general) exceeded: key_part=%s", key_part)
        raise _reject()
