"""Drive token key rotation (arch §9.5) — re-wrap DEKs under the new KEK.

Beat-driven: the operator publishes a new KEK (``NYAYA_DRIVE_TOKEN_KEK``),
bumps ``NYAYA_DRIVE_TOKEN_KEY_VERSION``, and archives the old key as
``NYAYA_DRIVE_TOKEN_KEK_V<n>``. The ``drive_rotate_tokens`` beat task then
re-wraps every row still under an older version, in batches, verifying each
row before it is committed. Idempotent: a no-op once all rows are current,
so the beat job can run on a fixed schedule indefinitely.

Rows are excluded when their tokens are already gone (pending rows carry no
ciphertext; revoked/disconnected rows are handled by destruction, §22.7) —
re-wrapping dead ciphertext would only surface as spurious failures.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.drive import DriveConnection
from app.services.drive_crypto import (
    DriveCryptoError,
    current_key_version,
    decrypt_refresh_token,
    load_keks,
    rewrap_blob,
)

logger = logging.getLogger(__name__)

#: Rows per transaction — bounds lock time and memory (§9.5 "in batches").
DEFAULT_BATCH_SIZE = 500

_LIVE_STATUSES = ("active", "pending")


def _pending_rows(db: Session, current_version: int, batch_size: int) -> list[DriveConnection]:
    """Live rows with a stored ciphertext still under an older KEK version."""
    return list(
        db.scalars(
            select(DriveConnection)
            .where(
                DriveConnection.token_key_version < current_version,
                DriveConnection.refresh_token_enc != b"",
                DriveConnection.status.in_(_LIVE_STATUSES),
            )
            .order_by(DriveConnection.id)
            .limit(batch_size)
        ).all()
    )


def rotate_all_rows(db: Session, *, batch_size: int = DEFAULT_BATCH_SIZE) -> dict:
    """Re-wrap all eligible rows under the current KEK; commit per batch.

    Returns ``{"rotated": int, "failed": int, "current_version": int}``.
    A row that fails verification is left untouched (still on the old
    version) and counted in ``failed``; the loop stops when a batch makes
    no progress so a persistently bad row cannot spin forever.
    """
    keks = load_keks()
    current = current_key_version()
    rotated = failed = 0
    while True:
        rows = _pending_rows(db, current, batch_size)
        if not rows:
            break
        batch_rotated = 0
        for row in rows:
            try:
                new_blob, plaintext = rewrap_blob(
                    row.refresh_token_enc,
                    row.token_nonce,
                    row.token_key_version,
                    current,
                    keks,
                )
                # Verify: the re-wrapped row must decrypt back to the same token.
                if (
                    decrypt_refresh_token(new_blob, row.token_nonce, current, kek=keks[current])
                    != plaintext
                ):
                    raise DriveCryptoError("post-rotation verification failed")
            except DriveCryptoError as exc:
                failed += 1
                logger.error("token rotation failed for connection %s: %s", row.id, exc)
                continue
            row.refresh_token_enc = new_blob
            row.token_key_version = current
            batch_rotated += 1
        db.commit()
        rotated += batch_rotated
        if batch_rotated == 0:
            break  # every row in this batch failed; do not spin
    return {"rotated": rotated, "failed": failed, "current_version": current}
