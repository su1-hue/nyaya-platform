"""Admin group (arch §21.16) — ops/finance/super console APIs. Phase 7."""

from fastapi import APIRouter

router = APIRouter(prefix="/admin", tags=["admin"])
