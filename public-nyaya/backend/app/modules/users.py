"""User group (arch §21.2) — profile, sessions, consents, privacy. Phase 1/3."""

from fastapi import APIRouter

router = APIRouter(prefix="/users", tags=["users"])
