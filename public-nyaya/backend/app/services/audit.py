"""Append-only audit writer — arch §8.8.1.

Every mutating endpoint records an ``audit_logs`` row in the same
transaction as the mutation. The app user has no UPDATE/DELETE on
``audit_logs`` at deploy time (§7.11), so rows are immutable by
construction.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.identity import AuditLog


def hash_ip(ip: str | None) -> str | None:
    """Salted SHA-256 of a client IP (PII minimisation, arch §22.4)."""
    if not ip:
        return None
    salt = get_settings().secret_key.get_secret_value()
    return hashlib.sha256(f"{salt}:{ip}".encode()).hexdigest()


def write_audit(
    db: Session,
    *,
    action: str,
    actor_type: str = "user",
    actor_id: int | None = None,
    actor_ip: str | None = None,
    target_kind: str | None = None,
    target_id: int | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    """Insert an audit row (caller commits the surrounding transaction)."""
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        actor_ip_hash=hash_ip(actor_ip),
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        before_state=before_state,
        after_state=after_state,
        reason=reason,
    )
    db.add(entry)
    return entry
