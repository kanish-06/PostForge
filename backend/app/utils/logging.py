"""Request IDs and privacy-safe request logging helpers."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from fastapi import Request

logger = logging.getLogger("postforge.requests")


def request_id_for(request: Request) -> str:
    """Return the per-request ID, creating one on first use."""

    current = getattr(request.state, "request_id", None)
    if current:
        return str(current)
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    return request_id


def mark_request_error(request: Request, code: str) -> None:
    """Remember the public error code so the request log can include it."""

    request.state.error_code = code


def log_request_summary(request: Request, status_code: int, started_at: float) -> None:
    """Log one structured line without article text, drafts, or query strings."""

    duration_ms = round((time.perf_counter() - started_at) * 1000, 1)
    source_type = getattr(request.state, "source_type", "-")
    platforms = getattr(request.state, "platforms", ())
    platform_text = ",".join(platforms) if platforms else "-"
    logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%s "
        "source=%s platforms=%s error_code=%s",
        request_id_for(request),
        request.method,
        request.url.path,
        status_code,
        duration_ms,
        source_type,
        platform_text,
        getattr(request.state, "error_code", None) or "-",
    )


def log_unexpected_error(request: Request, exc: BaseException) -> None:
    """Log only the exception type for unexpected failures, never its text."""

    logger.error(
        "unhandled error request_id=%s path=%s type=%s",
        request_id_for(request),
        request.url.path,
        type(exc).__name__,
    )


def set_generation_context(
    request: Request,
    *,
    source_type: str,
    platforms: list[Any],
) -> None:
    """Attach non-sensitive route metadata for the request log."""

    request.state.source_type = source_type
    request.state.platforms = tuple(
        getattr(platform, "value", str(platform)) for platform in platforms
    )
