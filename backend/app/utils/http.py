"""Shared JSON error envelope helpers."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from app.utils.logging import mark_request_error, request_id_for


def error_body(
    request: Request,
    code: str,
    message: str,
    details: dict | None = None,
) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id_for(request),
            "details": details,
        }
    }


def error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    details: dict | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build the shared envelope, remember the code, and echo the request ID."""

    mark_request_error(request, code)
    response_headers = {"X-Request-ID": request_id_for(request)}
    if headers:
        response_headers.update(headers)
    return JSONResponse(
        status_code=status_code,
        content=error_body(request, code, message, details),
        headers=response_headers,
    )
