"""API routes for PostForge."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.models.schemas import (
    ArticleInfo,
    DraftInfo,
    ErrorResponse,
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    PLATFORM_INFO,
    PLATFORM_ORDER,
    PlatformErrorInfo,
    PlatformsResponse,
    RegenerateRequest,
    RegenerateResponse,
    SourceInfo,
    SourceType,
    VoiceProfile,
    VoiceProfileRequest,
    VoiceProfileResponse,
)
from app.services.article import condense_article, prepare_article
from app.services.errors import BusyError, PostForgeError
from app.services.generator import BatchResult, generate_draft, generate_drafts_batch
from app.services.rate_limit import LLMConcurrencyLimiter, llm_limiter
from app.services.scraper import ScrapedPage, scrape_url
from app.services.url_guard import validate_public_url
from app.services.voice_profile import create_voice_profile
from app.utils.logging import request_id_for, set_generation_context

REGENERATE_TEMPERATURE = 0.9

router = APIRouter(
    prefix="/api",
    responses={422: {"model": ErrorResponse, "description": "Request validation or input error"}},
)


def get_url_validator() -> Callable[[str], str]:
    """Dependency seam so tests can bypass DNS without weakening production."""

    return validate_public_url


def get_scraper() -> Callable[..., ScrapedPage]:
    return scrape_url


def get_condenser() -> Callable[..., str]:
    return condense_article


def get_draft_generator() -> Callable[..., DraftInfo]:
    return generate_draft


def get_batch_draft_generator() -> Callable[..., BatchResult]:
    """Dependency seam for the one-call multi-platform generator."""

    return generate_drafts_batch


def get_voice_profile_creator() -> Callable[..., VoiceProfile]:
    """Dependency seam for the one-call voice-profile builder."""

    return create_voice_profile


def get_llm_limiter() -> LLMConcurrencyLimiter:
    """Dependency seam for the shared LLM concurrency limiter."""

    settings = get_settings()
    llm_limiter.limit = settings.llm_concurrency
    llm_limiter.acquire_timeout = settings.llm_concurrency_timeout_seconds
    return llm_limiter


@asynccontextmanager
async def _llm_slot(limiter: Any, timeout: float) -> AsyncIterator[None]:
    """Hold one LLM slot; raise ``BusyError`` if the queue wait times out."""

    slot = getattr(limiter, "slot", None)
    if slot is not None:
        async with slot():
            yield
        return

    # Accept a plain asyncio.Semaphore override (e.g. in tests).
    try:
        await asyncio.wait_for(limiter.acquire(), timeout)
    except TimeoutError as exc:
        raise BusyError() from exc
    try:
        yield
    finally:
        limiter.release()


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


@router.post("/generate", response_model=GenerateResponse)
async def generate(
    payload: GenerateRequest,
    request: Request,
    url_validator: Callable[[str], str] = Depends(get_url_validator),
    scrape: Callable[..., ScrapedPage] = Depends(get_scraper),
    condense: Callable[..., str] = Depends(get_condenser),
    draft_generator: Callable[..., BatchResult] = Depends(get_batch_draft_generator),
    limiter: Any = Depends(get_llm_limiter),
) -> GenerateResponse:
    """Scrape or accept article text, then generate all selected drafts in one call."""

    request_id = request_id_for(request)
    settings = get_settings()

    if payload.url is not None:
        url = await run_in_threadpool(url_validator, payload.url)
        page = await run_in_threadpool(scrape, url)
        document = await run_in_threadpool(
            prepare_article,
            page.text,
            title=page.title,
            source_url=url,
            condense=condense,
        )
        source = SourceInfo(type=SourceType.URL, url=url, title=document.title)
    else:
        article_text = payload.article_text or ""
        document = await run_in_threadpool(
            prepare_article,
            article_text,
            title="Pasted article",
            source_url=payload.source_url,
            condense=condense,
        )
        source = SourceInfo(type=SourceType.TEXT, url=payload.source_url, title=document.title)

    set_generation_context(
        request,
        source_type=source.type.value,
        platforms=payload.platforms,
    )

    drafts: list[DraftInfo] = []
    errors: list[PlatformErrorInfo] = []
    failures: list[PostForgeError] = []

    try:
        async with _llm_slot(limiter, settings.llm_concurrency_timeout_seconds):
            batch = await run_in_threadpool(
                draft_generator,
                payload.platforms,
                document.text,
                title=document.title,
                source_url=document.source_url,
                tone=payload.tone,
                point_of_view=payload.point_of_view,
                your_take=payload.your_take,
                voice_profile=payload.voice_profile,
                banned_words=payload.banned_words,
                settings=settings,
            )
    except PostForgeError as exc:
        # Whole-call failure (or busy queue): every selected platform failed.
        errors = [
            PlatformErrorInfo(platform=platform, code=exc.code, message=exc.message)
            for platform in payload.platforms
        ]
        failures = [exc]
    else:
        drafts = list(batch.drafts)
        errors = list(batch.errors)
        failures = list(batch.failures)

    if not drafts and failures:
        raise failures[0]

    return GenerateResponse(
        request_id=request_id,
        source=source,
        article=ArticleInfo(
            text=document.text,
            char_count=document.char_count,
            original_char_count=document.original_char_count,
            condensed=document.condensed,
            warnings=list(document.warnings),
        ),
        drafts=drafts,
        errors=errors,
    )


@router.post("/voice-profile", response_model=VoiceProfileResponse)
async def voice_profile(
    payload: VoiceProfileRequest,
    request: Request,
    profile_creator: Callable[..., VoiceProfile] = Depends(get_voice_profile_creator),
    limiter: Any = Depends(get_llm_limiter),
) -> VoiceProfileResponse:
    """Derive a compact style profile from samples in exactly one LLM call.

    Samples and the resulting profile are never stored server-side.
    """

    request_id = request_id_for(request)
    settings = get_settings()
    async with _llm_slot(limiter, settings.llm_concurrency_timeout_seconds):
        profile = await run_in_threadpool(
            profile_creator,
            payload.samples,
            settings=settings,
        )
    return VoiceProfileResponse(request_id=request_id, voice_profile=profile)


@router.post("/regenerate", response_model=RegenerateResponse)
async def regenerate(
    payload: RegenerateRequest,
    request: Request,
    draft_generator: Callable[..., DraftInfo] = Depends(get_draft_generator),
    limiter: Any = Depends(get_llm_limiter),
) -> RegenerateResponse:
    """Rewrite one draft from stored article text without scraping again."""

    request_id = request_id_for(request)
    settings = get_settings()
    set_generation_context(
        request,
        source_type="text",
        platforms=[payload.platform],
    )

    document = await run_in_threadpool(
        prepare_article,
        payload.article_text,
        condense_threshold=settings.max_article_chars,
        max_chars=settings.max_article_chars,
    )
    async with _llm_slot(limiter, settings.llm_concurrency_timeout_seconds):
        draft = await run_in_threadpool(
            draft_generator,
            payload.platform,
            document.text,
            title="",
            source_url=payload.source_url,
            previous_draft=payload.previous_draft,
            tone=payload.tone,
            point_of_view=payload.point_of_view,
            your_take=payload.your_take,
            voice_profile=payload.voice_profile,
            banned_words=payload.banned_words,
            temperature=REGENERATE_TEMPERATURE,
            settings=settings,
        )

    return RegenerateResponse(request_id=request_id, draft=draft)


__all__ = [
    "get_batch_draft_generator",
    "get_voice_profile_creator",
    "get_condenser",
    "get_draft_generator",
    "get_llm_limiter",
    "get_scraper",
    "get_url_validator",
    "request_id_for",
    "router",
]
