"""API routes for PostForge."""

from __future__ import annotations

import uuid
from collections.abc import Callable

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
)
from app.services.article import condense_article, prepare_article
from app.services.errors import PostForgeError
from app.services.generator import generate_draft
from app.services.scraper import ScrapedPage, scrape_url
from app.services.url_guard import validate_public_url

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


def request_id_for(request: Request) -> str:
    """Return the per-request ID, creating one on first use."""

    current = getattr(request.state, "request_id", None)
    if current:
        return str(current)
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    return request_id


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
    draft_generator: Callable[..., DraftInfo] = Depends(get_draft_generator),
) -> GenerateResponse:
    """Scrape or accept article text, then generate one draft per platform."""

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

    drafts: list[DraftInfo] = []
    errors: list[PlatformErrorInfo] = []
    failures: list[PostForgeError] = []

    for platform in payload.platforms:
        try:
            draft = await run_in_threadpool(
                draft_generator,
                platform,
                document.text,
                title=document.title,
                source_url=document.source_url,
                settings=settings,
            )
        except PostForgeError as exc:
            errors.append(
                PlatformErrorInfo(platform=platform, code=exc.code, message=exc.message)
            )
            failures.append(exc)
        else:
            drafts.append(draft)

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


@router.post("/regenerate", response_model=RegenerateResponse)
async def regenerate(
    payload: RegenerateRequest,
    request: Request,
    draft_generator: Callable[..., DraftInfo] = Depends(get_draft_generator),
) -> RegenerateResponse:
    """Rewrite one draft from stored article text without scraping again."""

    request_id = request_id_for(request)
    settings = get_settings()

    document = await run_in_threadpool(
        prepare_article,
        payload.article_text,
        condense_threshold=settings.max_article_chars,
        max_chars=settings.max_article_chars,
    )
    draft = await run_in_threadpool(
        draft_generator,
        payload.platform,
        document.text,
        title="",
        source_url=payload.source_url,
        previous_draft=payload.previous_draft,
        temperature=REGENERATE_TEMPERATURE,
        settings=settings,
    )

    return RegenerateResponse(request_id=request_id, draft=draft)


__all__ = [
    "get_condenser",
    "get_draft_generator",
    "get_scraper",
    "get_url_validator",
    "request_id_for",
    "router",
]
