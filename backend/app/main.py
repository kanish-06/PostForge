"""PostForge FastAPI application."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import request_id_for, router
from app.config import get_settings
from app.services.errors import PostForgeError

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


@app.exception_handler(PostForgeError)
async def postforge_error_handler(request: Request, exc: PostForgeError) -> JSONResponse:
    """Return the shared error envelope for expected domain failures."""

    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(request, exc.code, exc.message, exc.details),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Map source and platform mistakes to the documented 400/422 codes."""

    errors = exc.errors()
    for error in errors:
        message = str(error.get("msg", ""))
        if "not both" in message:
            return JSONResponse(
                status_code=400,
                content=error_body(
                    request,
                    "BOTH_SOURCES",
                    "Provide either a URL or the article text, not both.",
                ),
            )
        if "Exactly one of url or article_text is required" in message:
            return JSONResponse(
                status_code=400,
                content=error_body(
                    request,
                    "MISSING_SOURCE",
                    "Provide either a URL or the article text.",
                ),
            )

    for error in errors:
        location = error.get("loc", ())
        if "platforms" in location and error.get("type") in {"missing", "too_short"}:
            return JSONResponse(
                status_code=400,
                content=error_body(
                    request,
                    "INVALID_INPUT",
                    "Select at least one platform.",
                ),
            )

    return JSONResponse(
        status_code=422,
        content=error_body(request, "INVALID_INPUT", "Check the request and try again."),
    )


app.include_router(router)
