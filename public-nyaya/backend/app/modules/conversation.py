"""Conversation group (arch §21.8) — sessions, messages, SSE. Phase 4."""

from fastapi import APIRouter

router = APIRouter(prefix="/conversations", tags=["conversation"])
