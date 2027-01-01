"""Consent ledger (arch §21.2, §22.6) — read + withdraw. Phase 1.

Separate module from ``users`` because the §21.2 consent paths are
``/consents`` (not under ``/users``).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, success_envelope
from app.core.request_context import request_id_var
from app.db.models.identity import AuditLog, User, UserConsent
from app.db.session import get_db
from app.schemas.users import WithdrawConsentRequest
from app.services.audit import hash_ip, mark_audit_handled, write_audit
from app.services.sessions import get_current_user
from app.services.tokens import utcnow

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/consents", tags=["consents"])

VALID_PURPOSES = frozenset(
    {"platform_terms", "ai_processing", "drive_access", "lawyer_contact", "marketing"}
)

#: User-facing consequence shown at withdrawal time (arch §21.2 ``effect``).
CONSENT_EFFECTS = {
    "platform_terms": "Your account will be suspended until you re-accept the current terms.",
    "ai_processing": (
        "AI processing and chat for your cases will stop. "
        "Your documents stay in your Drive untouched."
    ),
    "drive_access": (
        "Nyaya loses access to your Google Drive; files you shared "
        "are no longer visible to us."
    ),
    "lawyer_contact": "Lawyers will no longer be able to contact you through the platform.",
    "marketing": "You will no longer receive marketing emails from Nyaya.",
}


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _latest_consents(db: Session, user_id: int) -> dict[str, UserConsent]:
    """Latest ledger row per purpose (append-only: newest id wins)."""
    rows = db.scalars(
        select(UserConsent).where(UserConsent.user_id == user_id).order_by(UserConsent.id.desc())
    ).all()
    latest: dict[str, UserConsent] = {}
    for row in rows:
        latest.setdefault(row.purpose, row)
    return latest


def _withdrawal_audit_ref(db: Session, row: UserConsent) -> int | None:
    """The audit row written when this consent row was created (withdrawal)."""
    return db.scalar(
        select(AuditLog.id)
        .where(
            AuditLog.action == "user.consent_withdrawn",
            AuditLog.target_kind == "user_consent",
            AuditLog.target_id == row.id,
        )
        .order_by(AuditLog.id.desc())
    )


@router.get("")
def list_consents(
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Consent ledger — latest state per purpose (arch §21.2, §33.2).

    Read-only: no audit, no TXN. ``audit_ref`` points at the
    ``audit_logs`` row written when the consent was withdrawn (null
    while granted — the grant happened at registration).
    """
    data = [
        {
            "purpose": row.purpose,
            "granted": row.consented,
            "version": row.terms_version,
            "granted_at": row.consented_at.isoformat() + "Z",
            "withdrawn_at": row.withdrawn_at.isoformat() + "Z" if row.withdrawn_at else None,
            "audit_ref": None if row.consented else _withdrawal_audit_ref(db, row),
        }
        for row in _latest_consents(db, user.id).values()
    ]
    return success_envelope(data, request_id_var.get())


@router.post("/{purpose}/withdraw")
def withdraw_consent(
    purpose: str,
    payload: WithdrawConsentRequest,
    request: Request,
    user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """Withdraw a consent — append-only new row + audit + sweep job (§21.2, §22.6).

    The original row is never mutated; a new row with ``consented=0``
    records the withdrawal (same ``terms_version``; its own timestamps).
    Unknown purpose or nothing granted → 404 ``consent.unknown_purpose``.
    Already withdrawn → idempotent no-op (no row, no audit — the guard is
    told explicitly so it does not write a fallback row either).
    """
    if purpose not in VALID_PURPOSES:
        raise AppError("consent.unknown_purpose", "Unknown consent purpose.", status_code=404)

    latest = _latest_consents(db, user.id).get(purpose)
    if latest is None:
        raise AppError(
            "consent.unknown_purpose", "No consent to withdraw for this purpose.", status_code=404
        )
    if not latest.consented:
        mark_audit_handled(request_id_var.get())
        return success_envelope(
            {"ok": True, "effect": CONSENT_EFFECTS[purpose]}, request_id_var.get()
        )

    now = utcnow()
    row = UserConsent(
        user_id=user.id,
        terms_version=latest.terms_version,
        purpose=purpose,
        consented=False,
        # The uq (user_id, terms_version, purpose, consented_at) excludes
        # `consented`, so the withdrawal row stamps its own time; the
        # original row keeps the acceptance history untouched.
        consented_at=now,
        withdrawn_at=now,
        channel=latest.channel,
        ip_hash=hash_ip(_client_ip(request)),
        terms_snapshot_url=latest.terms_snapshot_url,
    )
    db.add(row)
    db.flush()  # row.id for the audit target
    write_audit(
        db,
        action="user.consent_withdrawn",
        actor_id=user.id,
        actor_ip=_client_ip(request),
        target_kind="user_consent",
        target_id=row.id,
        before_state={"purpose": purpose, "granted": True, "version": latest.terms_version},
        after_state={"purpose": purpose, "granted": False, "withdrawn_at": now.isoformat()},
        reason=payload.reason,
    )
    db.commit()

    # Enqueue the sweep after commit (best-effort, like email delivery).
    try:
        from app.workers.tasks.sweep import consent_sweep

        consent_sweep.apply_async(kwargs={"user_id": user.id, "purpose": purpose})
    except Exception:  # noqa: BLE001 — broker outage must not fail the withdrawal
        logger.exception("consent-sweep enqueue failed user=%s purpose=%s", user.id, purpose)

    return success_envelope({"ok": True, "effect": CONSENT_EFFECTS[purpose]}, request_id_var.get())
