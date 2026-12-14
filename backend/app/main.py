"""PostForge FastAPI application."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import get_settings
from app.middleware import BodySizeLimitMiddleware, RateLimitMiddleware, RequestIDMiddleware
from app.services.errors import PostForgeError
from app.utils.http import error_response
from app.utils.logging import log_unexpected_error

settings = get_settings()

app = FastAPI(
    title="PostForge API",
    description="Turn a blog article into social media drafts.",
    version=settings.app_version,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(RateLimitMiddleware)
# Added last so the request ID is available to every inner middleware and route.
app.add_middleware(RequestIDMiddleware)


@app.exception_handler(PostForgeError)
async def postforge_error_handler(request: Request, exc: PostForgeError) -> JSONResponse:
    """Return the shared error envelope for expected domain failures."""

    return error_response(
        request,
        exc.status_code,
        exc.code,
        exc.message,
        exc.details,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Map source and platform mistakes to the documented 400/422/413 codes."""

    errors = exc.errors()
    for error in errors:
        message = str(error.get("msg", ""))
        if "not both" in message:
            return error_response(
                request,
                400,
                "BOTH_SOURCES",
                "Provide either a URL or the article text, not both.",
            )
        if "Exactly one of url or article_text is required" in message:
            return error_response(
                request,
                400,
                "MISSING_SOURCE",
                "Provide either a URL or the article text.",
            )

    for error in errors:
        location = error.get("loc", ())
        if (
            "article_text" in location
            and error.get("type") == "string_too_long"
        ):
            return error_response(
                request,
                413,
                "ARTICLE_TOO_LONG",
                "That article is too long. Paste a shorter excerpt "
                "(up to 100,000 characters).",
            )

    for error in errors:
        location = error.get("loc", ())
        if "platforms" in location and error.get("type") in {"missing", "too_short"}:
            return error_response(
                request,
                400,
                "INVALID_INPUT",
                "Select at least one platform.",
            )

    return error_response(
        request,
        422,
        "INVALID_INPUT",
        "Check the request and try again.",
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Never expose internals for unexpected failures; keep the request ID."""

    log_unexpected_error(request, exc)
    return error_response(
        request,
        500,
        "INTERNAL_ERROR",
        "Something went wrong. Please try again.",
    )


app.include_router(router)
