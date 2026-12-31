"""Auth group (arch §21.1) — register/login/logout/verify/reset. Phase 1."""

from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["auth"])
