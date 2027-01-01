"""Audit guard — global wiring for the audit log (F1.9, arch §8.8.1).

Endpoints write their own ``audit_logs`` row via ``write_audit`` inside
the mutation's transaction. This middleware is the safety net: when a
successful ``/api/v1`` mutation (POST/PUT/PATCH/DELETE → 2xx) completes
without an audit row, it writes a fallback ``unaudited.mutation`` row in
its own transaction and logs a warning. Phase 1 DoD — "audit rows
present for every mutation" — is thus guaranteed structurally.

Installed *before* the request-id middleware in ``create_app`` so it sits
innermost and can still read the request id after the response.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request

from app.core.request_context import request_id_var
from app.services.audit import pop_audit_handled, write_audit
from app.services.sessions import SESSION_COOKIE, resolve_session

logger = logging.getLogger(__name__)

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_FALLBACK_ACTION = "unaudited.mutation"


def _resolve_actor(request: Request) -> tuple[str, int | None]:
    """Best-effort attribution for the fallback row (rare path only)."""
    session_id = request.cookies.get(SESSION_COOKIE)
    if not session_id:
        return "system", None
    try:
        from app.db.session import get_session_factory

        with get_session_factory()() as db:
            info = resolve_session(db, session_id)
    except Exception:  # noqa: BLE001 — attribution must never break the response
        return "system", None
    if info is None:
        return "system", None
    return "user", info.user_id


def _write_fallback(request: Request, status_code: int) -> None:
    actor_type, actor_id = _resolve_actor(request)
    path = request.url.path
    try:
        from app.db.session import get_session_factory

        with get_session_factory()() as db:
            write_audit(
                db,
                action=_FALLBACK_ACTION,
                actor_type=actor_type,
                actor_id=actor_id,
                actor_ip=request.client.host if request.client else None,
                after_state={
                    "method": request.method,
                    "path": path,
                    "status": status_code,
                },
            )
            db.commit()
    except Exception:  # noqa: BLE001 — the mutation already succeeded
        logger.exception("audit guard: fallback row failed for %s %s", request.method, path)
    logger.warning("audit guard: mutation without audit row: %s %s", request.method, path)


def install_audit_guard(app: FastAPI) -> None:
    """Register the guard as the innermost HTTP middleware."""

    @app.middleware("http")
    async def audit_guard(request: Request, call_next):
        response = await call_next(request)
        if request.method in _MUTATING_METHODS and request.url.path.startswith("/api/v1"):
            # Consume the flag on every mutating request — even non-2xx —
            # so an endpoint that marks and then fails cannot leak entries.
            handled = pop_audit_handled(request_id_var.get())
            if 200 <= response.status_code < 300 and not handled:
                _write_fallback(request, response.status_code)
                # write_audit re-marked the request inside the fallback;
                # consume it so the flag map does not grow unbounded.
                pop_audit_handled(request_id_var.get())
        return response
