"""Ops endpoints: liveness, readiness, version, metrics (arch §37.1)."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from prometheus_client import generate_latest

from app import __version__
from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["ops"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness: process is up. No dependency checks."""
    return {"status": "ok"}


@router.get("/readyz")
async def readyz() -> JSONResponse:
    """Readiness: MySQL + Redis reachable (arch §23)."""
    checks: dict[str, str] = {}

    try:
        from sqlalchemy import text

        from app.db.session import get_engine

        engine = await asyncio.to_thread(get_engine)
        with engine.connect() as conn:
            await asyncio.to_thread(conn.execute, text("SELECT 1"))
        checks["mysql"] = "ok"
    except Exception as exc:  # noqa: BLE001 - readiness reports any failure
        checks["mysql"] = f"error: {exc.__class__.__name__}"

    try:
        from redis import Redis

        r = Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        await asyncio.to_thread(r.ping)
        r.close()
        checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = f"error: {exc.__class__.__name__}"

    ok = all(v == "ok" for v in checks.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "degraded", "checks": checks},
    )


@router.get("/api/v1/version")
async def version() -> dict[str, str]:
    settings = get_settings()
    return {"name": "nyaya-api", "version": __version__, "env": settings.env}


@router.get("/metrics")
async def metrics() -> JSONResponse:
    if not get_settings().metrics_enabled:
        return JSONResponse(status_code=404, content={"detail": "disabled"})
    return JSONResponse(content=generate_latest(), media_type="text/plain; version=0.0.4")
