"""Sweep tasks (default queue) — consent withdrawal effects (arch §22.6).

Enqueued by ``POST /consents/{purpose}/withdraw``. Phase 1 ships the
skeleton: the sweep verifies the withdrawal row and runs registered
effect handlers. No subsystem consumes consent state yet (Drive =
Phase 2, AI = Phase 4); handlers are added as each subsystem lands.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import select

from app.db.models.identity import UserConsent
from app.db.session import get_session_factory
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

# purpose -> handlers applied by the sweep (filled in by later phases).
_EFFECT_HANDLERS: dict[str, list[Callable[[int, str], None]]] = {}


@celery_app.task(name="app.workers.tasks.sweep.consent_sweep")
def consent_sweep(user_id: int, purpose: str) -> dict[str, Any]:
    """Apply the downstream effects of a consent withdrawal (arch §22.6)."""
    factory = get_session_factory()
    with factory() as db:
        row = db.scalar(
            select(UserConsent)
            .where(
                UserConsent.user_id == user_id,
                UserConsent.purpose == purpose,
                UserConsent.consented.is_(False),
            )
            .order_by(UserConsent.id.desc())
        )
    if row is None:
        logger.warning("consent-sweep: no withdrawal row user=%s purpose=%s", user_id, purpose)
        return {"user_id": user_id, "purpose": purpose, "applied": False, "reason": "no_withdrawal"}

    effects: list[str] = []
    for handler in _EFFECT_HANDLERS.get(purpose, []):
        handler(user_id, purpose)
        effects.append(handler.__name__)
    logger.info("consent-sweep: user=%s purpose=%s effects=%s", user_id, purpose, effects)
    return {"user_id": user_id, "purpose": purpose, "applied": True, "effects": effects}
