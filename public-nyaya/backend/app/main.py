"""FastAPI application factory (arch §21 router layout, §23 infra)."""

from __future__ import annotations

import logging
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import __version__
from app.core.audit_guard import install_audit_guard
from app.core.config import get_settings
from app.core.errors import AppError, error_envelope
from app.core.logging import configure_logging
from app.core.rate_limit import rate_limit_dependency
from app.core.request_context import request_id_var
from app.modules import api_router
from app.modules.health import router as health_router

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.env)

    # App-level: rate limiting runs before endpoint dependencies (i.e.
    # before session auth) for every /api/v1 route (arch §23.3, F1.10).
    app = FastAPI(
        title="Nyaya API",
        version=__version__,
        docs_url="/docs" if not settings.is_production else None,
        dependencies=[Depends(rate_limit_dependency)],
    )

    # Innermost: runs inside the request-id context so the guard can read
    # the request id after the response (arch §8.8.1, F1.9).
    install_audit_guard(app)

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = request.headers.get("X-Request-Id") or uuid.uuid4().hex
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-Id"] = rid
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        rid = request.headers.get("X-Request-Id", "-")
        return JSONResponse(
            status_code=exc.status_code,
            content=error_envelope(exc, rid),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """422s use the same {data, meta, error} envelope (arch §21.0)."""
        rid = request.headers.get("X-Request-Id", "-")
        error = AppError(
            "validation.error",
            "Request validation failed.",
            status_code=422,
            details=jsonable_encoder(exc.errors()),
        )
        return JSONResponse(status_code=422, content=error_envelope(error, rid))

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1")

    logger.info("nyaya api created env=%s version=%s", settings.env, __version__)
    return app


app = create_app()
