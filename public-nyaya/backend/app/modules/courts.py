"""Court group (arch §21.12) — court registry. Phase 3."""

from fastapi import APIRouter

router = APIRouter(prefix="/courts", tags=["courts"])
