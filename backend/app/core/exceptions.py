"""Centralized exception handling."""

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


def error_response(
    request: Request,
    code: str,
    message: str,
    status_code: int,
    details: object | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Create a consistent API error response."""
    request_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=status_code,
        headers=headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
                "details": details,
            }
        },
    )


def register_exception_handlers(application: FastAPI) -> None:
    """Register centralized API exception handlers."""

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            request,
            "VALIDATION_ERROR",
            "Request validation failed.",
            422,
            jsonable_encoder(exc.errors()),
        )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if isinstance(exc.detail, dict):
            code = str(exc.detail.get("code") or "HTTP_ERROR")
            message = str(exc.detail.get("message") or "Request failed.")
            return error_response(
                request, code, message, exc.status_code, headers=exc.headers
            )
        return error_response(
            request,
            "HTTP_ERROR",
            str(exc.detail),
            exc.status_code,
            headers=exc.headers,
        )

    @application.exception_handler(Exception)
    async def unexpected_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled application error",
            extra={"request_id": getattr(request.state, "request_id", None)},
        )
        return error_response(
            request,
            "INTERNAL_SERVER_ERROR",
            "An unexpected error occurred.",
            500,
        )
