"""Server-side sessions backing the ``nl_session`` cookie — arch §8.1.4, §22.2.

MySQL ``user_sessions`` is the source of truth; Redis ``sess:*`` is a
best-effort cache (evicted on revoke). Sliding expiry: 30 days for
citizen/lawyer, 12 h for admin. The expiry window is extended on
activity, at most once per 60 s (write-amplification guard).
"""

from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import Depends, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.redis import get_redis, redis_available
from app.db.models.identity import User, UserSession
from app.db.session import get_db
from app.services.audit import hash_ip
from app.services.tokens import utcnow

logger = logging.getLogger(__name__)

SESSION_COOKIE = "nl_session"
CITIZEN_TTL = timedelta(days=30)
ADMIN_TTL = timedelta(hours=12)
_SLIDE_INTERVAL = timedelta(seconds=60)
_UA_LIMIT = 255


def session_ttl(role: str) -> timedelta:
    """Sliding window per role — 30 d citizen/lawyer, 12 h admin (§22.2)."""
    return ADMIN_TTL if role == "admin" else CITIZEN_TTL


def new_session_id() -> str:
    """256-bit random session id (cookie value, §22.2)."""
    return secrets.token_hex(32)


def device_label_from_ua(user_agent: str | None) -> str:
    """Coarse device hint from the User-Agent string (§22.2 'device hint')."""
    if not user_agent:
        return "unknown"
    ua = user_agent.lower()
    if "mobile" in ua or "android" in ua or "iphone" in ua:
        return "mobile"
    if "tablet" in ua or "ipad" in ua:
        return "tablet"
    return "desktop"


@dataclass(slots=True)
class SessionInfo:
    """Resolved session (cache-friendly; no ORM object)."""

    session_id: str
    user_id: int
    role: str
    expires_at: datetime
    last_seen_at: datetime


def _cache_key(session_id: str) -> str:
    return f"sess:{session_id}"


def _cache_set(info: SessionInfo) -> None:
    if not redis_available():
        return
    try:
        ttl = max(1, int((info.expires_at - utcnow()).total_seconds()))
        get_redis().set(
            _cache_key(info.session_id),
            json.dumps(
                {
                    "user_id": info.user_id,
                    "role": info.role,
                    "expires_at": info.expires_at.isoformat(),
                    "last_seen_at": info.last_seen_at.isoformat(),
                }
            ),
            ex=ttl,
        )
    except Exception:
        logger.warning("session cache set failed session=%s", info.session_id, exc_info=True)


def _cache_get(session_id: str) -> SessionInfo | None:
    if not redis_available():
        return None
    try:
        raw = get_redis().get(_cache_key(session_id))
    except Exception:
        logger.warning("session cache read failed session=%s", session_id, exc_info=True)
        return None
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        info = SessionInfo(
            session_id=session_id,
            user_id=data["user_id"],
            role=data["role"],
            expires_at=datetime.fromisoformat(data["expires_at"]),
            last_seen_at=datetime.fromisoformat(data["last_seen_at"]),
        )
    except (ValueError, KeyError, TypeError):
        return None
    return info if info.expires_at > utcnow() else None


def _cache_evict(session_id: str) -> None:
    if not redis_available():
        return
    try:
        get_redis().delete(_cache_key(session_id))
    except Exception:
        logger.warning("session cache evict failed session=%s", session_id, exc_info=True)


def create_session(
    db: Session, user: User, *, ip: str | None = None, user_agent: str | None = None
) -> UserSession:
    """Insert the server-side session record and prime the cache."""
    now = utcnow()
    session = UserSession(
        session_id=new_session_id(),
        user_id=user.id,
        ip_hash=hash_ip(ip),
        user_agent=(user_agent or "")[:_UA_LIMIT] or None,
        device_label=device_label_from_ua(user_agent),
        created_at=now,
        last_seen_at=now,
        expires_at=now + session_ttl(user.role),
    )
    db.add(session)
    db.flush()
    _cache_set(SessionInfo(session.session_id, user.id, user.role, session.expires_at, now))
    return session


def resolve_session(db: Session, session_id: str) -> SessionInfo | None:
    """Return the session if valid (unrevoked, unexpired), else None.

    Cache-aside: a warm Redis hit avoids the MySQL read; misses fall
    through to the table and repopulate the cache.
    """
    cached = _cache_get(session_id)
    if cached is not None:
        return cached
    row = db.get(UserSession, session_id)
    if row is None or row.revoked_at is not None:
        return None
    now = utcnow()
    if row.expires_at <= now:
        return None
    user = db.get(User, row.user_id)
    if user is None:
        return None
    info = SessionInfo(row.session_id, row.user_id, user.role, row.expires_at, row.last_seen_at)
    _cache_set(info)
    return info


def touch_session(db: Session, info: SessionInfo) -> None:
    """Sliding expiry: extend the window on activity, at most once / 60 s."""
    now = utcnow()
    if now - info.last_seen_at < _SLIDE_INTERVAL:
        return
    ttl = session_ttl(info.role)
    db.execute(
        update(UserSession)
        .where(UserSession.session_id == info.session_id)
        .where(UserSession.revoked_at.is_(None))
        .values(last_seen_at=now, expires_at=now + ttl)
    )
    info.last_seen_at = now
    info.expires_at = now + ttl
    db.commit()
    _cache_set(info)


def revoke_session(db: Session, session_id: str) -> None:
    """Soft revoke (``revoked_at``) + cache eviction — §22.2 'single UPDATE + Redis flush'.

    The row is kept (not deleted) so the session history stays auditable.
    """
    now = utcnow()
    db.execute(
        update(UserSession).where(UserSession.session_id == session_id).values(revoked_at=now)
    )
    db.commit()
    _cache_evict(session_id)


def revoke_all_sessions(
    db: Session, user_id: int, *, except_session_id: str | None = None
) -> list[str]:
    """Soft-revoke every active session of a user in one UPDATE (§22.2).

    Optionally spares one session (the caller's, for change-password).
    Returns the revoked session ids so the caller can flush the cache
    after its own commit — the caller owns the transaction (§33.1 TXN ✔).
    """
    now = utcnow()
    conditions = [UserSession.user_id == user_id, UserSession.revoked_at.is_(None)]
    if except_session_id is not None:
        conditions.append(UserSession.session_id != except_session_id)
    session_ids = list(db.scalars(select(UserSession.session_id).where(*conditions)))
    if session_ids:
        db.execute(update(UserSession).where(*conditions).values(revoked_at=now))
    return session_ids


def evict_session_cache(session_id: str) -> None:
    """Cache eviction for callers outside this module (bulk revocations)."""
    _cache_evict(session_id)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:  # noqa: B008
    """Dependency: authenticated user from the ``nl_session`` cookie.

    Raises 401 ``auth.invalid_session`` when the cookie is missing, the
    session is revoked/expired, or the account is no longer active.
    """
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        raise AppError("auth.invalid_session", "Authentication is required.", status_code=401)
    info = resolve_session(db, session_id)
    if info is None:
        raise AppError(
            "auth.invalid_session", "Session is invalid or has expired.", status_code=401
        )
    touch_session(db, info)
    user = db.get(User, info.user_id)
    if user is None or user.status != "active":
        raise AppError(
            "auth.invalid_session", "Session is invalid or has expired.", status_code=401
        )
    return user
