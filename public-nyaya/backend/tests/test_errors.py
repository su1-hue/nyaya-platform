"""AppError + {data, meta, error} envelope (arch §21.0)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.core.errors import AppError, error_envelope


def test_app_error_attributes():
    err = AppError("auth.email_exists", "Email already registered", 409, details={"email": "a@b.c"})
    assert err.code == "auth.email_exists"
    assert err.message == "Email already registered"
    assert err.status_code == 409
    assert err.details == {"email": "a@b.c"}
    assert str(err) == "Email already registered"


def test_error_envelope_shape():
    err = AppError("case.not_found", "Case not found", 404)
    body = error_envelope(err, "req-1")
    assert body == {
        "data": None,
        "error": {"code": "case.not_found", "message": "Case not found", "details": None},
        "meta": {"request_id": "req-1"},
    }


def test_app_error_handler_in_fastapi():
    app = FastAPI()

    @app.exception_handler(AppError)
    async def handler(request, exc: AppError):
        rid = request.headers.get("X-Request-Id", "-")
        return JSONResponse(status_code=exc.status_code, content=error_envelope(exc, rid))

    @app.get("/boom")
    async def boom():
        raise AppError("test.boom", "It boomed", status_code=422, details={"k": 1})

    resp = TestClient(app).get("/boom", headers={"X-Request-Id": "req-9"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["data"] is None
    assert body["error"]["code"] == "test.boom"
    assert body["error"]["details"] == {"k": 1}
    assert body["meta"]["request_id"] == "req-9"
