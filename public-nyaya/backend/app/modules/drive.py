"""Drive group (arch §21.5) — OAuth connect, accounts, sync. Phase 2."""

from fastapi import APIRouter

router = APIRouter(prefix="/drive", tags=["drive"])
