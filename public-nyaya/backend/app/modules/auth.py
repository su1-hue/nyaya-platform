"""Auth group (arch §21.1) — register/login/logout/verify/reset. Phase 1."""

from __future__ import annotations

import logging
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, success_envelope
from app.core.request_context import request_id_var
from app.db.models.identity import EmailVerification, User, UserConsent, UserProfile
from app.db.models.system_settings import SystemSetting
from app.db.session import get_db
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    VerifyEmailRequest,
)
from app.services.audit import hash_ip, write_audit
from app.services.email import (
    EmailSender,
    get_email_sender,
    reset_password_email,
    verification_email,
)
from app.services.lockout import get_login_lockout, lockout_key
from app.services.password import (
    UnsupportedHashError,
    WrongPasswordError,
    hash_password,
    verify_password,
)
from app.services.ratelimit import counter_key, get_counter
from app.services.sessions import (
    SESSION_COOKIE,
    create_session,
    evict_session_cache,
    get_current_user,
    resolve_session,
    revoke_all_sessions,
    revoke_session,
    session_ttl,
)
from app.services.tokens import (
    MAX_TOKEN_ATTEMPTS,
    TOKEN_TTL,
    generate_token,
    hash_token,
    utcnow,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

_TEMP_LOGICAL_CODE_RE = re.compile(r"^T[0-9a-f]{15}$")


def _current_terms_version(db: Session) -> str:
    """The published T&C version clients must accept (arch §8.8.2, §22.11)."""
    row = db.get(SystemSetting, "terms_current_version")
    if row is None:
        raise AppError(
            "auth.terms_unavailable",
            "Terms & Conditions are not configured on this deployment.",
            status_code=500,
        )
    return str(row.value)


def _derive_full_name(email: str) -> str:
    """Placeholder display name from the email local-part (arch §21.1 omits a
    name field at registration; the real name is set via PUT /users/me/profile)."""
    local = email.split("@", 1)[0]
    parts = [p for p in re.split(r"[._+\-]+", local) if p]
    name = " ".join(p[:1].upper() + p[1:] for p in parts)[:120]
    return name or "User"


def _validate_registration(payload: RegisterRequest, current_terms: str) -> None:
    """Business validation beyond pydantic (arch §21.1, §22.11, §33.1)."""
    if payload.terms_version_accepted != current_terms:
        raise AppError(
            "auth.terms_outdated",
            "The accepted terms version is not the current one.",
            status_code=422,
            details={"current_terms_version": current_terms},
        )
    granted = {c.purpose: c.granted for c in payload.consents}
    if not granted.get("platform_terms", False):
        raise AppError(
            "auth.consent_required",
            "You must accept the platform terms to create an account.",
            status_code=422,
        )


@router.post("/register", status_code=201)
def register(
    request: Request,
    payload: RegisterRequest,
    db: Session = Depends(get_db),  # noqa: B008
    sender: EmailSender = Depends(get_email_sender),  # noqa: B008
) -> dict:
    """Create a citizen/lawyer account (arch §21.1, §33.1, §36.1).

    Single transaction: users + user_profiles + user_consents +
    email_verifications + audit_logs. The verification email is sent
    best-effort after commit.
    """
    email = payload.email.lower()
    ip = request.client.host if request.client else None

    current_terms = _current_terms_version(db)
    _validate_registration(payload, current_terms)

    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise AppError(
            "auth.email_exists",
            "An account with this email already exists.",
            status_code=409,
        )

    now = utcnow()
    token = generate_token()

    user = User(
        logical_code="T" + secrets.token_hex(7),  # placeholder; final code below
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        locale=payload.language,
    )
    db.add(user)
    db.flush()  # obtain the autoincrement id
    user.logical_code = f"USR-{user.id:06d}"  # arch §8.1.1: USR-000123, API-facing

    db.add(
        UserProfile(
            user_id=user.id,
            full_name=_derive_full_name(email),
            preferred_language=payload.language,
        )
    )

    for consent in payload.consents:
        db.add(
            UserConsent(
                user_id=user.id,
                terms_version=current_terms,
                purpose=consent.purpose,
                consented=consent.granted,
                consented_at=now,
                channel="checkbox",
                ip_hash=hash_ip(ip),
            )
        )

    db.add(
        EmailVerification(
            user_id=user.id,
            purpose="verify_email",
            token_hash=hash_token(token),
            expires_at=now + TOKEN_TTL,
        )
    )

    write_audit(
        db,
        action="auth.register",
        actor_id=user.id,
        actor_ip=ip,
        target_kind="user",
        target_id=user.id,
        after_state={"role": payload.role, "email_verified": False},
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(
            "auth.email_exists",
            "An account with this email already exists.",
            status_code=409,
        ) from None

    try:
        sender.send(verification_email(email, token, get_settings().public_base_url))
    except Exception:  # noqa: BLE001 - delivery is best-effort; account stands
        logger.exception("failed to send verification email to %s", email)

    data = {
        "user_id": user.logical_code,
        "email_verified": False,
        "verification_sent_at": now.isoformat() + "Z",
    }
    return success_envelope(data, request_id_var.get())


def _fail_token_attempt(db: Session, row: EmailVerification, now) -> None:
    """Count a failed verification; lock the token after 5 attempts (§22.2)."""
    row.attempts += 1
    if row.attempts >= MAX_TOKEN_ATTEMPTS:
        row.consumed_at = now


@router.post("/verify-email")
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Confirm the registered email with the single-use token (arch §21.1, §33.1).

    Unknown, consumed, or expired tokens all map to 404 auth.token_invalid
    (no oracle). The token row is marked consumed, not deleted, so the
    attempts/audit trail survives (§8.1.6).
    """
    now = utcnow()
    row = db.scalar(
        select(EmailVerification).where(
            EmailVerification.token_hash == hash_token(payload.token),
            EmailVerification.purpose == "verify_email",
            EmailVerification.consumed_at.is_(None),
        )
    )
    if row is None:
        raise AppError(
            "auth.token_invalid",
            "The verification token is invalid or has already been used.",
            status_code=404,
        )
    if row.expires_at < now:
        _fail_token_attempt(db, row, now)
        db.commit()
        raise AppError(
            "auth.token_invalid",
            "The verification token has expired.",
            status_code=404,
        )

    user = db.get(User, row.user_id)
    if user is None:
        raise AppError(
            "auth.token_invalid",
            "The verification token is invalid or has already been used.",
            status_code=404,
        )

    user.email_verified_at = now
    row.consumed_at = now
    write_audit(
        db,
        action="auth.email_verified",
        actor_id=user.id,
        target_kind="user",
        target_id=user.id,
        after_state={"email_verified": True},
    )
    db.commit()
    return success_envelope({"ok": True}, request_id_var.get())


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
) -> JSONResponse:
    """Authenticate and issue the ``nl_session`` cookie (arch §21.1, §22.2).

    Wrong credentials (unknown email or bad password) are indistinguishable:
    both return 401 ``auth.invalid_credentials`` (no account-existence oracle).
    Five failures per (email, IP) lock the pair for 15 minutes (423
    ``auth.locked``), with progressive backoff on repeat lockouts.
    """
    email = payload.email.lower()
    ip = _client_ip(request)
    lockout = get_login_lockout()
    key = lockout_key(email, ip)

    if lockout.is_locked(key):
        raise AppError(
            "auth.locked",
            "Too many failed login attempts. Try again in a few minutes.",
            status_code=423,
        )

    user = db.scalar(select(User).where(User.email == email))
    password_ok = False
    if user is not None and user.password_hash:
        try:
            verify_password(payload.password, user.password_hash)
            password_ok = True
        except (WrongPasswordError, UnsupportedHashError):
            password_ok = False

    if user is None or not password_ok or user.status != "active":
        lockout.record_failure(key)
        raise AppError(
            "auth.invalid_credentials",
            "Invalid email or password.",
            status_code=401,
        )

    lockout.reset(key)
    now = utcnow()
    user.last_login_at = now
    session = create_session(db, user, ip=ip, user_agent=request.headers.get("user-agent"))
    write_audit(
        db,
        action="auth.login",
        actor_id=user.id,
        actor_ip=ip,
        target_kind="user",
        target_id=user.id,
        after_state={"role": user.role, "device": session.device_label},
    )
    db.commit()

    data = {
        "session_cookie": SESSION_COOKIE,
        "user": {
            "id": user.logical_code,
            "role": user.role,
            "email_verified": user.email_verified_at is not None,
        },
    }
    response = JSONResponse(content=success_envelope(data, request_id_var.get()))
    response.set_cookie(
        SESSION_COOKIE,
        session.session_id,
        max_age=int(session_ttl(user.role).total_seconds()),
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/logout")
def logout(
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
) -> JSONResponse:
    """Revoke the caller's session (arch §21.1, §22.2)."""
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        raise AppError("auth.invalid_session", "Authentication is required.", status_code=401)
    info = resolve_session(db, session_id)
    if info is None:
        raise AppError(
            "auth.invalid_session", "Session is invalid or has expired.", status_code=401
        )

    revoke_session(db, session_id)
    write_audit(
        db,
        action="auth.logout",
        actor_id=info.user_id,
        actor_ip=_client_ip(request),
        target_kind="user",
        target_id=info.user_id,
        after_state={"session_revoked": True},
    )
    db.commit()

    response = JSONResponse(content=success_envelope({"ok": True}, request_id_var.get()))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


# --- password reset + change (arch §21.1, §33.1) -----------------------------

RESET_ISSUANCE_LIMIT = 3  # tokens/hour/user, §8.1.6
_RESET_WINDOW = timedelta(hours=1)


@router.post("/password-reset")
def password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    sender: EmailSender = Depends(get_email_sender),  # noqa: B008
) -> dict:
    """Request a password-reset link (arch §21.1, §33.1).

    Always returns 200 ``{"sent": true}`` — unknown emails behave exactly
    like known ones (no account-existence oracle). Issuance is limited to
    3 tokens/hour/user (§8.1.6, Redis counter); a new token supersedes any
    outstanding one, so at most one reset link is live per user.
    """
    email = payload.email.lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and user.status == "active":
        count = get_counter().incr(counter_key("reset", email), _RESET_WINDOW)
        if count <= RESET_ISSUANCE_LIMIT:
            now = utcnow()
            token = generate_token()
            stale = db.scalars(
                select(EmailVerification).where(
                    EmailVerification.user_id == user.id,
                    EmailVerification.purpose == "password_reset",
                    EmailVerification.consumed_at.is_(None),
                )
            ).all()
            for row in stale:
                row.consumed_at = now  # superseded; row kept for the audit trail
            db.add(
                EmailVerification(
                    user_id=user.id,
                    purpose="password_reset",
                    token_hash=hash_token(token),
                    expires_at=now + TOKEN_TTL,
                )
            )
            write_audit(
                db,
                action="auth.password_reset_requested",
                actor_id=user.id,
                actor_ip=_client_ip(request),
                target_kind="user",
                target_id=user.id,
                after_state={"superseded": len(stale)},
            )
            db.commit()
            try:
                sender.send(reset_password_email(email, token, get_settings().public_base_url))
            except Exception:  # noqa: BLE001 - delivery is best-effort
                logger.exception("failed to send password reset email to %s", email)
    return success_envelope({"sent": True}, request_id_var.get())


@router.post("/password-reset/confirm")
def password_reset_confirm(
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Set a new password with the single-use reset token (arch §21.1, §33.1).

    Kills every session of the account (single UPDATE + Redis flush, §22.2)
    so a stolen session cannot survive the reset. Unknown, consumed, and
    expired tokens all map to 404 ``auth.token_invalid`` (no oracle).
    """
    now = utcnow()
    row = db.scalar(
        select(EmailVerification).where(
            EmailVerification.token_hash == hash_token(payload.token),
            EmailVerification.purpose == "password_reset",
            EmailVerification.consumed_at.is_(None),
        )
    )
    if row is None:
        raise AppError(
            "auth.token_invalid",
            "The reset token is invalid or has already been used.",
            status_code=404,
        )
    if row.expires_at < now:
        _fail_token_attempt(db, row, now)
        db.commit()
        raise AppError(
            "auth.token_invalid",
            "The reset token has expired.",
            status_code=404,
        )

    user = db.get(User, row.user_id)
    if user is None:
        raise AppError(
            "auth.token_invalid",
            "The reset token is invalid or has already been used.",
            status_code=404,
        )

    user.password_hash = hash_password(payload.new_password)
    row.consumed_at = now
    revoked_ids = revoke_all_sessions(db, user.id)
    write_audit(
        db,
        action="auth.password_reset",
        actor_id=user.id,
        target_kind="user",
        target_id=user.id,
        after_state={"sessions_revoked": len(revoked_ids)},
    )
    db.commit()
    for session_id in revoked_ids:
        evict_session_cache(session_id)
    return success_envelope({"ok": True}, request_id_var.get())


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Change the password of the authenticated user (arch §21.1, §33.1).

    Revokes every other session (the current one survives, so the user is
    not logged out mid-page). Wrong current password → 401
    ``auth.wrong_password``.
    """
    if user.password_hash is None:
        raise AppError(
            "auth.wrong_password", "The current password is incorrect.", status_code=401
        )
    try:
        verify_password(payload.current_password, user.password_hash)
    except (WrongPasswordError, UnsupportedHashError):
        raise AppError(
            "auth.wrong_password", "The current password is incorrect.", status_code=401
        ) from None

    current_session_id = request.cookies.get(SESSION_COOKIE)
    user.password_hash = hash_password(payload.new_password)
    revoked_ids = revoke_all_sessions(db, user.id, except_session_id=current_session_id)
    write_audit(
        db,
        action="auth.password_changed",
        actor_id=user.id,
        actor_ip=_client_ip(request),
        target_kind="user",
        target_id=user.id,
        after_state={"other_sessions_revoked": len(revoked_ids)},
    )
    db.commit()
    for session_id in revoked_ids:
        evict_session_cache(session_id)
    return success_envelope({"ok": True}, request_id_var.get())
