"""Document group (arch §21.6) — upload credentials, import, versions. Phase 3."""

from fastapi import APIRouter

router = APIRouter(prefix="/documents", tags=["documents"])
