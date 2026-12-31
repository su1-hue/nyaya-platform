"""Per-request context (request id propagation for logs and responses)."""

from __future__ import annotations

import contextvars

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "nyaya_request_id", default="-"
)
