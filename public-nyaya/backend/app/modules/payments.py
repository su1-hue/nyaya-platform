"""Payment group (arch §21.13) — intents, webhooks, invoices. Phase 6."""

from fastapi import APIRouter

router = APIRouter(prefix="/payments", tags=["payments"])
