"""Auth group (arch §21.1) — register/login/logout/verify/reset. Phase 1."""

from __future__ import annotations

import logging
import re
import secrets

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, success_envelope
from app.core.request_context import request_id_var
from app.db.models.identity import EmailVerification, User, UserConsent, UserProfile
from app.db.models.system_settings import SystemSetting
from app.db.session import get_db
from app.schemas.auth import RegisterRequest
from app.services.audit import hash_ip, write_audit
from app.services.email import EmailSender, get_email_sender, verification_email
from app.services.password import hash_password
from app.services.tokens import TOKEN_TTL, generate_token, hash_token, utcnow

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
