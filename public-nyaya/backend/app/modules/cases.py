"""Case group (arch §21.3) — case CRUD, timeline, progress. Phase 3."""

from fastapi import APIRouter

router = APIRouter(prefix="/cases", tags=["cases"])
