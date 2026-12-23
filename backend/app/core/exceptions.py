"""Domain errors and the single JSON error envelope: {"error": {"code", "message", "request_id"}}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.context import get_request_id

logger = logging.getLogger(__name__)


class NISFError(Exception):
    status_code = 400
    code = "nisf_error"

    def __init__(self, message: str, details: dict | None = None, headers: dict[str, str] | None = None) -> None:
        self.message = message
        self.details = details or {}
        self.headers = headers or {}
        super().__init__(message)


class NotFoundError(NISFError):
    status_code = 404
    code = "not_found"


class UnsafeContentError(NISFError):
    status_code = 422
    code = "unsafe_content"


class UnsupportedLanguageError(NISFError):
    status_code = 422
    code = "unsupported_language"


class InvalidFeedbackError(NISFError):
    status_code = 422
    code = "invalid_feedback"


class ConflictError(NISFError):
    status_code = 409
    code = "conflict"


class ServiceUnavailableError(NISFError):
    status_code = 503
    code = "service_unavailable"


class RateLimitExceededError(NISFError):
    status_code = 429
    code = "rate_limit_exceeded"


class RequestTooLargeError(NISFError):
    status_code = 413
    code = "request_too_large"


class JobCancelledError(NISFError):
    status_code = 409
    code = "job_cancelled"


class JobTimeoutError(NISFError):
    status_code = 504
    code = "job_timeout"


_HTTP_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "request_too_large",
    422: "validation_error",
    429: "rate_limit_exceeded",
    503: "service_unavailable",
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message, "request_id": get_request_id()}
    if details:
        error["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error}, headers=headers)


def _sanitize_validation_details(details: list[dict]) -> list[dict]:
    sanitized: list[dict] = []
    for item in details:
        clean: dict = {}
        for key, value in item.items():
            if key == "ctx" and isinstance(value, dict):
                clean[key] = {k: str(v) for k, v in value.items()}
            elif key == "input":
                continue  # never echo user input (may be a password)
            else:
                clean[key] = value
        sanitized.append(clean)
    return sanitized


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(NISFError)
    async def nisf_handler(request: Request, exc: NISFError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, details=exc.details, headers=exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "http_error")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return error_response(exc.status_code, code, message, headers=getattr(exc, "headers", None))

    async def _validation(_: Request, exc: ValidationError | RequestValidationError) -> JSONResponse:
        return error_response(
            422,
            "validation_error",
            "Invalid payload",
            details=_sanitize_validation_details([dict(error) for error in exc.errors()]),
        )

    app.add_exception_handler(ValidationError, _validation)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _validation)  # type: ignore[arg-type]

    @app.exception_handler(PyMongoError)
    async def database_handler(request: Request, exc: PyMongoError) -> JSONResponse:
        logger.error("database_error", extra={"error": str(exc)})
        return error_response(503, "database_error", "Database operation failed")

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception")
        details = {"exception": type(exc).__name__} if get_settings().debug else None
        return error_response(500, "internal_error", "Internal server error", details=details)
