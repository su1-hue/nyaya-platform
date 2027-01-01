"""User group (arch §21.2) — profile, sessions, consents, privacy. Phase 1/3."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, success_envelope
from app.core.request_context import request_id_var
from app.db.models.gazetteer import City, District, Locality, State
from app.db.models.identity import User, UserConsent, UserProfile, UserSession
from app.db.session import get_db
from app.schemas.users import UpdateProfileRequest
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


# --- profile (arch §21.2, §33.2) ---------------------------------------------


def _profile_payload(profile: UserProfile) -> dict:
    return {
        "full_name": profile.full_name,
        "phone": profile.phone,
        "date_of_birth": profile.date_of_birth.isoformat() if profile.date_of_birth else None,
        "preferred_language": profile.preferred_language,
        "home_state_id": profile.home_state_id,
        "home_city_id": profile.home_city_id,
        "avatar_drive_file_id": profile.avatar_drive_file_id,
        "bio": profile.bio,
    }


def _validate_locations(db: Session, payload: UpdateProfileRequest) -> None:
    """Gazetteer validation per §33.2 — unknown or inconsistent location → 422."""
    if payload.home_state_id is not None:
        state = db.get(State, payload.home_state_id)
        if state is None or not state.is_active:
            raise AppError("user.unknown_location", "Unknown home state.", status_code=422)
    if payload.home_city_id is not None:
        city = db.get(City, payload.home_city_id)
        if city is None or not city.is_active:
            raise AppError("user.unknown_location", "Unknown home city.", status_code=422)
        if payload.home_state_id is not None:
            district = db.get(District, city.district_id)
            if district is None or district.state_id != payload.home_state_id:
                raise AppError(
                    "user.unknown_location",
                    "City does not belong to the given state.",
                    status_code=422,
                )
    if payload.home_locality_id is not None:
        locality = db.get(Locality, payload.home_locality_id)
        if locality is None or not locality.is_active:
            raise AppError("user.unknown_location", "Unknown home locality.", status_code=422)
        if payload.home_city_id is not None and locality.city_id != payload.home_city_id:
            raise AppError(
                "user.unknown_location",
                "Locality does not belong to the given city.",
                status_code=422,
            )


@router.get("/me")
def get_me(
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Own identity + profile + current consent state (arch §21.2, §33.2).

    Read-only: no audit, no TXN (§33.2). Consents are the latest row per
    purpose from the append-only ledger.
    """
    profile = db.get(UserProfile, user.id)
    rows = db.scalars(
        select(UserConsent).where(UserConsent.user_id == user.id).order_by(UserConsent.id.desc())
    ).all()
    latest: dict[str, UserConsent] = {}
    for row in rows:
        latest.setdefault(row.purpose, row)
    data = {
        "user": {
            "id": user.logical_code,
            "email": user.email,
            "email_verified": user.email_verified_at is not None,
            "role": user.role,
            "locale": user.locale,
            "mfa_enabled": user.mfa_enabled,
            "last_login_at": user.last_login_at.isoformat() + "Z" if user.last_login_at else None,
            "created_at": user.created_at.isoformat() + "Z",
        },
        "profile": _profile_payload(profile) if profile else None,
        "consents": [
            {
                "purpose": row.purpose,
                "granted": row.consented,
                "version": row.terms_version,
                "granted_at": row.consented_at.isoformat() + "Z",
                "withdrawn_at": row.withdrawn_at.isoformat() + "Z" if row.withdrawn_at else None,
            }
            for row in latest.values()
        ],
    }
    return success_envelope(data, request_id_var.get())


@router.put("/me/profile")
def update_profile(
    payload: UpdateProfileRequest,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Edit the display/contact profile (arch §21.2, §33.2).

    State/city/locality are validated against the gazetteer (unknown or
    inconsistent → 422 ``user.unknown_location``). ``home_locality_id`` is
    validated but not persisted — the §8.1.2 table has no locality column.
    Single TXN + audit.
    """
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise AppError("user.profile_missing", "Profile is missing.", status_code=500)

    _validate_locations(db, payload)

    before = {
        "full_name": profile.full_name,
        "phone": profile.phone,
        "preferred_language": profile.preferred_language,
        "home_state_id": profile.home_state_id,
        "home_city_id": profile.home_city_id,
    }
    profile.full_name = payload.display_name
    profile.phone = payload.phone
    profile.preferred_language = payload.language
    profile.home_state_id = payload.home_state_id
    profile.home_city_id = payload.home_city_id
    write_audit(
        db,
        action="user.profile_updated",
        actor_id=user.id,
        target_kind="user",
        target_id=user.id,
        before_state=before,
        after_state={
            "full_name": payload.display_name,
            "phone": payload.phone,
            "preferred_language": payload.language,
            "home_state_id": payload.home_state_id,
            "home_city_id": payload.home_city_id,
        },
    )
    db.commit()
    return success_envelope({"profile": _profile_payload(profile)}, request_id_var.get())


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
