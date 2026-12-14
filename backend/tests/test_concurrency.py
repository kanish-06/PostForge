"""LLM concurrency (semaphore) tests for Phase D step 16.

Partial per-platform failure is already covered by
``test_api.py::test_generate_returns_partial_success_with_a_platform_error``
and ``test_generate_with_all_platforms_failing_returns_the_first_error``;
these tests cover the remaining semaphore/BUSY behaviour.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.models.schemas import PLATFORM_INFO, DraftInfo, Platform, PlatformErrorInfo
from app.services.errors import BusyError, LLMRateLimitedError
from app.services.generator import BatchResult
from app.services.rate_limit import LLMConcurrencyLimiter

ARTICLE_TEXT = (
    "Small teams ship faster because every decision has one owner. "
    "A short chain of command keeps feedback close to the work, so fewer "
    "handoffs stand between an idea and a release. That is the real advantage."
)


@contextmanager
def dependency_overrides(mapping: dict[Any, Any]) -> Iterator[None]:
    app.dependency_overrides.update(mapping)
    try:
        yield
    finally:
        app.dependency_overrides.clear()


def make_draft(platform: Platform, text: str = "A generated draft. #Product") -> DraftInfo:
    return DraftInfo(
        platform=platform,
        text=text,
        char_count=len(text),
        limit=PLATFORM_INFO[platform].max_chars,
        over_limit=False,
        hashtags=["#Product"],
        source_url_included=False,
        warnings=[],
    )


def no_condense(text: str) -> str:
    raise AssertionError("Condensing should not run for a short article.")


class FlakyGenerator:
    """Fails for X with a provider error, succeeds for other platforms."""

    def __call__(self, platform: Platform, article: str, **kwargs: Any) -> DraftInfo:
        if platform == Platform.X:
            raise LLMRateLimitedError()
        return make_draft(platform)


class BatchFlakyGenerator:
    """Batch version: X fails per-platform, other platforms succeed."""

    def __call__(self, platforms: Any, article: str, **kwargs: Any) -> BatchResult:
        drafts, errors, failures = [], [], []
        for platform in platforms:
            if platform == Platform.X:
                exc = LLMRateLimitedError()
                errors.append(PlatformErrorInfo(platform=platform, code=exc.code, message=exc.message))
                failures.append(exc)
            else:
                drafts.append(make_draft(platform))
        return BatchResult(drafts=drafts, errors=errors, failures=failures)


def exhausted_limiter() -> LLMConcurrencyLimiter:
    # No slots and a short queue wait: acquisition must time out quickly.
    return LLMConcurrencyLimiter(limit=0, acquire_timeout=0.05)


def test_llm_limiter_times_out_with_busy_error() -> None:
    limiter = LLMConcurrencyLimiter(limit=1, acquire_timeout=0.05)

    async def exercise() -> None:
        async with limiter.slot():
            with pytest.raises(BusyError):
                async with limiter.slot():
                    pass  # pragma: no cover - never reached

    asyncio.run(exercise())


def test_llm_limiter_releases_slot_after_use() -> None:
    limiter = LLMConcurrencyLimiter(limit=1, acquire_timeout=0.5)

    async def exercise() -> None:
        for _ in range(3):
            async with limiter.slot():
                pass

    asyncio.run(exercise())


def test_generate_returns_busy_503_when_llm_slots_exhausted(
    client: TestClient,
) -> None:
    started = time.perf_counter()
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: BatchFlakyGenerator(),
            routes.get_condenser: lambda: no_condense,
            routes.get_llm_limiter: exhausted_limiter,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"article_text": ARTICLE_TEXT, "platforms": ["x", "linkedin"]},
        )
    elapsed = time.perf_counter() - started

    # All platforms failed (busy), so the first failure surfaces as 503.
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BUSY"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert elapsed < 5.0  # did not hang on the queue


def test_regenerate_returns_busy_503_when_llm_slots_exhausted(
    client: TestClient,
) -> None:
    with dependency_overrides(
        {
            routes.get_draft_generator: lambda: FlakyGenerator(),
            routes.get_condenser: lambda: no_condense,
            routes.get_llm_limiter: exhausted_limiter,
        }
    ):
        response = client.post(
            "/api/regenerate",
            json={"article_text": ARTICLE_TEXT, "platform": "linkedin"},
        )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BUSY"


def test_slot_is_released_when_a_platform_fails(client: TestClient) -> None:
    # Limit 1 with one slot held per batch call: if the slot leaked after a
    # per-platform failure inside the batch, the next request would time
    # out with BUSY instead of succeeding as a partial success again.
    limiter = LLMConcurrencyLimiter(limit=1, acquire_timeout=0.5)
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: BatchFlakyGenerator(),
            routes.get_condenser: lambda: no_condense,
            routes.get_llm_limiter: lambda: limiter,
        }
    ):
        for _ in range(2):
            response = client.post(
                "/api/generate",
                json={"article_text": ARTICLE_TEXT, "platforms": ["x", "linkedin"]},
            )
            assert response.status_code == 200

    body = response.json()
    assert [draft["platform"] for draft in body["drafts"]] == ["linkedin"]
    assert body["errors"][0]["code"] == "LLM_RATE_LIMITED"
