"""Application domain exceptions and standardized HTTP error handlers."""

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_ctx

logger = logging.getLogger(__name__)

_SENSITIVE_FIELDS = frozenset(
    {"password", "password_hash", "id_token", "setup_token", "refresh_token", "access_token"}
)


class AppError(Exception):
    """Base exception for controlled application errors."""

    def __init__(
        self,
        message: str,
        code: str = "app_error",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}
        self.headers = headers or {}


def _error_body(
    code: str,
    message: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
            "request_id": request_id_ctx.get(),
        }
    }


def _sanitize_validation_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Strip sensitive input values such as passwords or tokens from validation payloads."""
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        item = {k: v for k, v in dict(err).items() if k != "input"}
        loc = [str(part) for part in item.get("loc", [])]
        if not any(part in _SENSITIVE_FIELDS for part in loc) and "input" in err:
            item["input"] = err["input"]
        sanitized.append(item)
    return sanitized


def _friendly_validation_message(errors: list[dict[str, Any]]) -> str:
    """Produce a clear, human-readable summary for the first validation failure."""
    if not errors:
        return "Request validation failed."
    first = errors[0]
    loc = [str(part) for part in first.get("loc", []) if part != "body"]
    field_name = loc[-1] if loc else "input"
    err_type = str(first.get("type", ""))
    if field_name == "password" and err_type == "string_too_short":
        return "Password must be at least 8 characters long."
    if field_name == "email":
        return "Please enter a valid email address."
    if field_name == "full_name" and err_type == "string_too_short":
        return "Full name must be at least 2 characters long."
    msg = str(first.get("msg", "Request validation failed."))
    return msg.removeprefix("Value error, ")


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers for consistent JSON error contracts."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(code=exc.code, message=exc.message, details=exc.details),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized = _sanitize_validation_errors(exc.errors())
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_body(
                code="validation_error",
                message=_friendly_validation_message(sanitized),
                details={"fields": sanitized},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(
                code=f"http_{exc.status_code}",
                message=str(exc.detail),
            ),
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        if isinstance(exc, OperationalError):
            logger.error("Database connection or operational error: %s", exc)
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=_error_body(
                    code="database_unavailable",
                    message=(
                        "Database connection failed. Ensure PostgreSQL is running "
                        "or configure SQLite for local development."
                    ),
                ),
            )
        logger.exception("Unhandled database exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(
                code="database_error",
                message="A database error occurred while processing your request.",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(
                code="internal_server_error",
                message="An unexpected internal error occurred.",
            ),
        )
