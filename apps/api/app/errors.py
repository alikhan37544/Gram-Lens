"""Typed application errors and the public error envelope."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("gramlens.errors")


class AppError(Exception):
    """An error safe to expose to the client via the API error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        retryable: bool = False,
        provider: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.provider = provider

    def envelope(self, request_id: str) -> dict[str, Any]:
        error: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.provider:
            error["provider"] = self.provider
        error["request_id"] = request_id
        return {"error": error}


def request_id_for(request: Request) -> str:
    return getattr(request.state, "request_id", None) or uuid.uuid4().hex


def _response(request: Request, error: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=error.status_code,
        content=error.envelope(request_id_for(request)),
    )


_HTTP_MAP: dict[int, tuple[str, str, bool]] = {
    400: ("bad_request", "Malformed request.", False),
    401: ("unauthorized", "Authentication required.", False),
    403: ("forbidden", "Request not allowed.", False),
    404: ("not_found", "Not found.", False),
    405: ("bad_request", "Method not allowed.", False),
    409: (
        "idempotency_conflict",
        "The idempotency key was reused with a different payload.",
        False,
    ),
    413: ("payload_too_large", "Upload is too large.", False),
    415: ("bad_request", "Unsupported media type.", False),
    422: ("schema_invalid", "Request validation failed.", False),
    429: ("rate_limited", "Too many requests. Try again later.", True),
    502: ("provider_error", "The model provider failed.", True),
    504: ("provider_timeout", "The model provider timed out.", True),
}


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:  # noqa: ARG001
        return _response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(part) for part in first.get("loc", ()))
        message = first.get("msg", "Malformed input.")
        if loc:
            message = f"{loc}: {message}"
        return _response(request, AppError("bad_request", message, status_code=400))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, message, retryable = _HTTP_MAP.get(
            exc.status_code, ("internal_error", "Request failed.", exc.status_code >= 500)
        )
        return _response(
            request,
            AppError(code, message, status_code=exc.status_code, retryable=retryable),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        rid = request_id_for(request)
        logger.exception("unhandled error request_id=%s", rid, exc_info=exc)
        return _response(request, AppError("internal_error", "Internal error.", status_code=500))
