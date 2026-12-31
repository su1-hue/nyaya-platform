"""Internal ops group (arch §21.17) — service-token endpoints, LAN-only. Phase 0+."""

from fastapi import APIRouter

router = APIRouter(prefix="/internal", tags=["internal"])
