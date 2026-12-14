"""HTTP middleware for request IDs and privacy-safe request logging."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings
from app.services.errors import ArticleTooLongError, RateLimitedError
from app.services.rate_limit import rate_limiter
from app.utils.http import error_response
from app.utils.logging import log_request_summary, request_id_for

RATE_LIMITED_PATHS = {"/api/generate", "/api/regenerate", "/api/voice-profile"}


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a UUID to every request, echo it, and log one summary line."""

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request_id_for(request)
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log_request_summary(request, 500, started_at)
            raise

        response.headers["X-Request-ID"] = request_id
        log_request_summary(request, response.status_code, started_at)
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP sliding-window limit on the expensive POST endpoints only."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method != "POST" or request.url.path not in RATE_LIMITED_PATHS:
            return await call_next(request)

        settings = get_settings()
        key = request.client.host if request.client else "unknown"
        allowed, retry_after = rate_limiter.check(
            key,
            limit=settings.rate_limit_requests,
            window_seconds=float(settings.rate_limit_window_seconds),
        )
        if allowed:
            return await call_next(request)

        exc = RateLimitedError()
        return error_response(
            request,
            exc.status_code,
            exc.code,
            exc.message,
            exc.details,
            headers={"Retry-After": str(retry_after)},
        )


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized request bodies by Content-Length before routing."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method not in {"POST", "PUT", "PATCH"}:
            return await call_next(request)

        raw_length = request.headers.get("content-length")
        if raw_length is None:
            return await call_next(request)
        try:
            content_length = int(raw_length)
        except ValueError:
            return await call_next(request)

        if content_length <= get_settings().max_request_bytes:
            return await call_next(request)

        exc = ArticleTooLongError()
        return error_response(
            request,
            exc.status_code,
            exc.code,
            exc.message,
            exc.details,
        )
