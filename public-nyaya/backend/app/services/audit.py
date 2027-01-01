"""Append-only audit writer — arch §8.8.1.

Every mutating endpoint records an ``audit_logs`` row in the same
transaction as the mutation. The app user has no UPDATE/DELETE on
``audit_logs`` at deploy time (§7.11), so rows are immutable by
construction.

F1.9 additions:

- **PII redaction on write** (arch §22.4): ``before_state``,
  ``after_state`` and ``reason`` are sanitized before insertion —
  email addresses and phone numbers in any string are masked, and
  values under PII keys (phone, DOB, password, …) are replaced
  wholesale.
- **Global wiring**: ``write_audit`` marks the current request as
  audit-handled; the audit-guard middleware (``app.core.audit_guard``)
  writes a fallback ``unaudited.mutation`` row for any successful
  ``/api/v1`` mutation that completed without one, so "an audit row
  exists for every mutation" (Phase 1 DoD) is guaranteed
  structurally, not by convention.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.request_context import request_id_var
from app.db.models.identity import AuditLog

_MASK = "***"

# --- PII redaction (arch §22.4) ----------------------------------------------

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_E164_PHONE_RE = re.compile(r"\+[1-9]\d{7,14}")
# Indian mobile: 10 digits starting 6-9, optionally with 0 or 91 trunk prefix.
_IN_PHONE_RE = re.compile(r"(?<!\d)(?:0|91)?[6-9]\d{9}(?!\d)")

# Key segments whose values are PII containers and must be masked wholesale.
# Deliberately excludes "email": the value regex masks real addresses, while
# flag keys such as ``email_verified`` must survive intact.
_PII_KEY_SEGMENTS = frozenset(
    {
        "phone",
        "mobile",
        "telephone",
        "tel",
        "dob",
        "birth",
        "birthdate",
        "password",
        "passwd",
        "passphrase",
        "secret",
        "token",
        "apikey",
        "aadhaar",
        "pan",
        "ssn",
        "passport",
    }
)


def _is_pii_key(key: str) -> bool:
    return any(seg.lower() in _PII_KEY_SEGMENTS for seg in key.split("_"))


def _mask_email(match: re.Match[str]) -> str:
    local, _, domain = match.group(0).partition("@")
    return (local[:1] if local else "") + "***@" + domain


def _mask_phone(match: re.Match[str]) -> str:
    value = match.group(0)
    return "*" * max(len(value) - 4, 1) + value[-4:]


def _redact_string(value: str) -> str:
    value = _EMAIL_RE.sub(_mask_email, value)
    value = _E164_PHONE_RE.sub(_mask_phone, value)
    value = _IN_PHONE_RE.sub(_mask_phone, value)
    return value


def redact_pii(value: Any) -> Any:
    """Recursively mask PII in a value before it reaches the audit log.

    - dicts: values under PII keys (``phone``, ``dob``, ``password``, …)
      are replaced with ``***``; other values are processed recursively.
    - lists/tuples: elements processed recursively.
    - strings: embedded email addresses and phone numbers are masked.
    - everything else (ints, bools, datetimes, None) passes through.
    """
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and _is_pii_key(key):
                out[key] = _MASK if item is not None else None
            else:
                out[key] = redact_pii(item)
        return out
    if isinstance(value, (list, tuple)):
        return [redact_pii(item) for item in value]
    if isinstance(value, str):
        return _redact_string(value)
    return value


# --- request-level audit flag (global wiring) ---------------------------------

# request_id -> True. Written by ``write_audit`` (or explicitly by an
# endpoint whose 2xx path intentionally writes no row), consumed by the
# audit-guard middleware. Module-level dict on purpose: it must be visible
# across the threadpool/context hops FastAPI makes between the middleware
# and sync endpoints.
_audit_handled: dict[str, bool] = {}


def mark_audit_handled(request_id: str | None) -> None:
    """Flag a request as audit-handled.

    Called by ``write_audit``; endpoints whose successful path
    intentionally writes no audit row (e.g. the idempotent consent
    re-withdrawal no-op) call it directly so the guard stays quiet.
    """
    if request_id and request_id != "-":
        _audit_handled[request_id] = True


def pop_audit_handled(request_id: str) -> bool:
    """Consume the flag for a request (audit guard only)."""
    return _audit_handled.pop(request_id, False)


# --- writer --------------------------------------------------------------------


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
    """Insert an audit row (caller commits the surrounding transaction).

    States and reason are PII-redacted on write (§22.4). Marks the
    current request as audit-handled for the audit guard.
    """
    mark_audit_handled(request_id_var.get())
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        actor_ip_hash=hash_ip(actor_ip),
        action=action,
        target_kind=target_kind,
        target_id=target_id,
        before_state=redact_pii(before_state),
        after_state=redact_pii(after_state),
        reason=redact_pii(reason),
    )
    db.add(entry)
    return entry
