"""Single-use email tokens — arch §8.1.6, §22.2.

Only the SHA-256 hash of the emailed token is ever stored. Tokens are
256-bit random hex; TTL is 30 minutes for both email verification and
password reset (§22.2: "password reset tokens single-use, 30-min TTL").
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

TOKEN_BYTES = 32  # 256-bit
TOKEN_TTL = timedelta(minutes=30)
MAX_TOKEN_ATTEMPTS = 5  # lock a token after 5 failed verifications (§22.2)


def utcnow() -> datetime:
    """Naive UTC now — DATETIME(3) columns are tz-naive UTC throughout."""
    return datetime.now(UTC).replace(tzinfo=None)


def generate_token() -> str:
    """256-bit random token as 64 lowercase hex chars."""
    return secrets.token_hex(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """SHA-256 hex digest of a token (the only form stored in MySQL)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
