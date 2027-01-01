"""Shared fixtures."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True, scope="module")
def _celery_reconnect(request):
    """Point the shared Celery app at this module's Redis container.

    Integration modules each run their own Redis container, but the
    Celery app is a process-wide singleton: without this, its cached
    producer pool keeps publishing to the previous module's (already
    torn down) Redis. Modules without a ``redis_url`` fixture (unit
    tests) are skipped.
    """
    from pytest import FixtureLookupError

    try:
        url = request.getfixturevalue("redis_url")
    except FixtureLookupError:
        yield
        return

    from app.workers.celery_app import celery_app

    celery_app.conf.update(broker_url=url, result_backend=url)
    celery_app.amqp._producer_pool = None
    yield
