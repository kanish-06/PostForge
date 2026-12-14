"""API routes for PostForge."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.models.schemas import (
    ErrorResponse,
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    PLATFORM_INFO,
    PLATFORM_ORDER,
    PlatformsResponse,
)

router = APIRouter(
    prefix="/api",
    responses={422: {"model": ErrorResponse, "description": "Request validation or input error"}},
)


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Report that the app is running and that LLM settings are present."""

    settings = get_settings()
    return HealthResponse(
        status="ok",
        llm_configured=settings.llm_configured,
        version=settings.app_version,
    )


@router.get("/platforms", response_model=PlatformsResponse)
def platforms() -> PlatformsResponse:
    """Return platform metadata so limits live in one place."""

    return PlatformsResponse(platforms=[PLATFORM_INFO[platform] for platform in PLATFORM_ORDER])


@router.post("/generate", response_model=GenerateResponse, status_code=501)
def generate(_: GenerateRequest) -> GenerateResponse:
    """Generation is implemented in Phase C; the contract is in place now."""

    raise HTTPException(status_code=501, detail="Generation is not implemented yet.")
