"""Common tasks (default queue)."""

from __future__ import annotations

from typing import Any

from app.workers.celery_app import celery_app


@celery_app.task(name="app.workers.tasks.common.ping")
def ping(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Round-trip probe used by integration tests and ops."""
    return {"pong": True, "payload": payload}
