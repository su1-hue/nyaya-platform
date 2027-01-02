"""Drive sync tasks (sync queue) — Phase 2."""

from __future__ import annotations

import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.sync.drive_rotate_tokens")
def drive_rotate_tokens(batch_size: int = 500) -> dict:
    """Re-wrap drive token DEKs under the current KEK (arch §9.5).

    Beat-driven and idempotent: no-op when every row is already at the
    current key version.
    """
    from app.db.session import get_session_factory
    from app.services.drive_rotation import rotate_all_rows

    db = get_session_factory()()
    try:
        report = rotate_all_rows(db, batch_size=batch_size)
    finally:
        db.close()
    logger.info("drive token rotation: %s", report)
    return report
