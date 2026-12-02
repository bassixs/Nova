"""Unified error envelope, application exceptions, and FastAPI exception handlers."""

import logging
from contextvars import ContextVar
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")

logger = logging.getLogger("novalab.errors")


class AppError(Exception):
    """Domain/API error serialized into the standard NOVA LAB error envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def build_error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build standard API error response envelope."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": request_id_ctx.get() or "req_unknown",
        }
    }


def _map_http_status_to_code(http_status: int) -> str:
    mapping = {
        400: "VALIDATION_ERROR",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        429: "LIMIT_EXCEEDED",
        502: "AI_PROVIDER_ERROR",
        503: "EMERGENCY_STOP_ACTIVE",
    }
    return mapping.get(http_status, "HTTP_ERROR")


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers conforming to api-contracts.md."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=build_error_payload(
                code="VALIDATION_ERROR",
                message="Невалидные параметры запроса.",
                details={"fields": fields},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = _map_http_status_to_code(exc.status_code)
        detail = exc.detail if isinstance(exc.detail, str) else "Ошибка обработки запроса."
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(code=code, message=detail),
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled application error",
            extra={"extra_data": {"type": type(exc).__name__}},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                code="INTERNAL_ERROR",
                message="Внутренняя ошибка сервера.",
            ),
        )
