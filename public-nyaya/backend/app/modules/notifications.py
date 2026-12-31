"""Notification group (arch §21.15) — in-app notifications. Phase 6."""

from fastapi import APIRouter

router = APIRouter(prefix="/notifications", tags=["notifications"])
