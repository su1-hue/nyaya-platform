"""User group (arch §21.2) — profile, sessions, consents, privacy. Phase 1/3."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, success_envelope
from app.core.request_context import request_id_var
from app.db.models.identity import User, UserSession
from app.db.session import get_db
from app.services.audit import write_audit
from app.services.sessions import (
    SESSION_COOKIE,
    evict_session_cache,
    get_current_user,
    revoke_all_sessions,
    revoke_session,
)
from app.services.tokens import utcnow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])


# --- session management (arch §21.2, §33.2) ----------------------------------


@router.get("/me/sessions")
def list_sessions(
    request: Request,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """List the caller's active sessions (arch §21.2, §33.2).

    ``ip_range`` is null: only a salted hash of the IP is stored (§22.4),
    so no raw address can be displayed.
    """
    now = utcnow()
    current_session_id = request.cookies.get(SESSION_COOKIE)
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .where(UserSession.expires_at > now)
        .order_by(UserSession.created_at.desc())
    ).all()
    data = [
        {
            "id": row.session_id,
            "device_hint": row.device_label,
            "ip_range": None,
            "created_at": row.created_at.isoformat() + "Z",
            "last_seen_at": row.last_seen_at.isoformat() + "Z",
            "current": row.session_id == current_session_id,
        }
        for row in rows
    ]
    return success_envelope(data, request_id_var.get())


@router.delete("/me/sessions/{session_id}")
def kill_session(
    session_id: str,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Revoke one of the caller's sessions (arch §21.2, §33.2).

    Foreign or already-dead sessions are 404 (object-level: no 403 oracle,
    §22.3). Soft revoke + cache evict (§22.2).
    """
    row = db.get(UserSession, session_id)
    if row is None or row.user_id != user.id or row.revoked_at is not None:
        raise AppError("user.session_not_found", "Session not found.", status_code=404)

    revoke_session(db, session_id)
    write_audit(
        db,
        action="user.session_revoked",
        actor_id=user.id,
        target_kind="user",
        target_id=user.id,
        after_state={"session_id": session_id, "revoked": True},
    )
    db.commit()
    return success_envelope({"ok": True}, request_id_var.get())


@router.post("/me/sessions/logout-all")
def logout_all(
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Revoke every session of the caller, including the current one (§21.2, §33.2).

    Single UPDATE + Redis flush (§22.2). The caller is logged out
    everywhere — the response is the last thing their cookie sees.
    """
    revoked_ids = revoke_all_sessions(db, user.id)
    write_audit(
        db,
        action="user.sessions_revoked_all",
        actor_id=user.id,
        target_kind="user",
        target_id=user.id,
        after_state={"sessions_revoked": len(revoked_ids)},
    )
    db.commit()
    for session_id in revoked_ids:
        evict_session_cache(session_id)
    return success_envelope({"ok": True}, request_id_var.get())
