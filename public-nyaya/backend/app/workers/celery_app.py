"""Celery application — broker/result Redis, four queues (arch §20.5).

Queues: extract, ai, sync, default (G-5: reports/ops tasks route to default).
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("nyaya", broker=settings.redis_url, backend=settings.redis_url)

celery_app.conf.update(
    task_default_queue="default",
    task_routes={
        "app.workers.tasks.extract.*": {"queue": "extract"},
        "app.workers.tasks.ai.*": {"queue": "ai"},
        "app.workers.tasks.sync.*": {"queue": "sync"},
    },
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    # Beat schedules. The drive token rotation job is idempotent (no-op when
    # all rows are already on the current KEK version), so a fixed daily
    # cadence is safe; premium-expiry / consent-sweep / reaper land later.
    beat_schedule={
        "drive-token-key-rotation": {
            "task": "app.workers.tasks.sync.drive_rotate_tokens",
            "schedule": crontab(hour=3, minute=15),
        },
    },
)
