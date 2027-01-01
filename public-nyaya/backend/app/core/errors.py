"""Stable machine error codes and the {data, meta, error} envelope (arch §21.0)."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Application error carrying a stable machine code (e.g. 'auth.email_exists')."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        self.headers = headers


def success_envelope(data: Any, request_id: str) -> dict[str, Any]:
    return {"data": data, "meta": {"request_id": request_id}, "error": None}


def error_envelope(error: AppError, request_id: str) -> dict[str, Any]:
    return {
        "data": None,
        "error": {
            "code": error.code,
            "message": error.message,
            "details": error.details,
        },
        "meta": {"request_id": request_id},
    }
