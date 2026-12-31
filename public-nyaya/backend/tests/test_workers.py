"""Celery app: four queues, routing, eager round-trip (F0.4 verification)."""

from __future__ import annotations


def test_default_queue():
    from app.workers.celery_app import celery_app

    assert celery_app.conf.task_default_queue == "default"


def _queue_for(task_name: str) -> str:
    from app.workers.celery_app import celery_app

    return celery_app.amqp.router.route({}, task_name)["queue"].name


def test_task_routing_to_named_queues():
    assert _queue_for("app.workers.tasks.extract.process_document") == "extract"
    assert _queue_for("app.workers.tasks.ai.analyze") == "ai"
    assert _queue_for("app.workers.tasks.sync.poll_drive") == "sync"
    # common tasks fall through to the default queue
    assert _queue_for("app.workers.tasks.common.ping") == "default"


def test_worker_hardening_settings():
    from app.workers.celery_app import celery_app

    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.worker_prefetch_multiplier == 1


def test_ping_roundtrip_eager():
    from app.workers.tasks.common import ping

    # .apply() runs the task locally (no broker needed) and returns the result.
    result = ping.apply(args=[{"hello": "world"}])
    assert result.get() == {"pong": True, "payload": {"hello": "world"}}
