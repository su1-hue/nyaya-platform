"""Unit tests for F1.8 building blocks: consent effects, schema, sweep routing.

Run with: pytest -m "not integration"
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.modules.consents import CONSENT_EFFECTS, VALID_PURPOSES
from app.schemas.users import WithdrawConsentRequest


def test_consent_effects_cover_all_purposes():
    assert set(CONSENT_EFFECTS) == set(VALID_PURPOSES)
    assert VALID_PURPOSES == {
        "platform_terms",
        "ai_processing",
        "drive_access",
        "lawyer_contact",
        "marketing",
    }
    for effect in CONSENT_EFFECTS.values():
        assert isinstance(effect, str) and len(effect) > 10


def test_withdraw_consent_request_reason_optional():
    assert WithdrawConsentRequest().reason is None
    assert WithdrawConsentRequest(reason="no longer agree").reason == "no longer agree"


def test_withdraw_consent_request_reason_max_length():
    with pytest.raises(ValidationError):
        WithdrawConsentRequest(reason="x" * 501)


def test_consent_sweep_routes_to_default_queue():
    from app.workers.celery_app import celery_app

    queue = celery_app.amqp.router.route(
        {}, "app.workers.tasks.sweep.consent_sweep"
    )["queue"].name
    assert queue == "default"
