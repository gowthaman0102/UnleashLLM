"""Application HTTP middleware: request ID, security headers, and body-size guards."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach a request identifier to requests and responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened security headers across API responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        path = request.url.path
        if (
            path.startswith(settings.api_v1_prefix)
            or settings.app_env.lower() == "production"
        ):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            )
        if path.startswith(f"{settings.api_v1_prefix}/auth") or path.startswith(
            f"{settings.api_v1_prefix}/admin"
        ):
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("Pragma", "no-cache")
        if (
            settings.app_env.strip().lower() == "production"
            or request.url.scheme == "https"
        ):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized JSON or multipart requests before unbounded memory buffering."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method in {"POST", "PUT", "PATCH"}:
            content_type = (request.headers.get("content-type") or "").lower()
            if "multipart/form-data" in content_type:
                max_bytes = (settings.max_upload_mb + 2) * 1024 * 1024
            else:
                max_bytes = settings.max_json_body_bytes
            raw_length = request.headers.get("content-length")
            if raw_length:
                try:
                    content_length = int(raw_length)
                except ValueError:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": {
                                "code": "INVALID_CONTENT_LENGTH",
                                "message": "Invalid Content-Length header.",
                                "request_id": getattr(
                                    request.state, "request_id", None
                                ),
                                "details": None,
                            }
                        },
                    )
                if content_length > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={
                            "error": {
                                "code": "PAYLOAD_TOO_LARGE",
                                "message": "Request body exceeds configured size limit.",
                                "request_id": getattr(
                                    request.state, "request_id", None
                                ),
                                "details": None,
                            }
                        },
                    )
        return await call_next(request)
