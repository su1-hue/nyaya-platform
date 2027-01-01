"""API routers, one module per architecture §21 group.

Stub routers are mounted empty; each is filled in by its phase (see PROGRESS.md).
"""

from __future__ import annotations

from fastapi import APIRouter

from app.modules import (
    admin,
    ai,
    auth,
    cases,
    categories,
    consents,
    conversation,
    courts,
    discovery,
    documents,
    drive,
    internal,
    lawyers,
    notifications,
    payments,
    subscriptions,
    users,
)

api_router = APIRouter()
for _module in (
    auth,
    users,
    consents,
    cases,
    categories,
    drive,
    documents,
    ai,
    conversation,
    lawyers,
    discovery,
    courts,
    payments,
    subscriptions,
    notifications,
    admin,
    internal,
):
    api_router.include_router(_module.router)
