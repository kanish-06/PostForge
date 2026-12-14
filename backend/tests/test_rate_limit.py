"""Rate limiting and body-size tests for Phase D step 15."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.models.schemas import PLATFORM_INFO, DraftInfo, Platform
from app.services.generator import BatchResult
from app.services.rate_limit import RateLimiter, rate_limiter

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


def make_draft(platform: Platform, article: str, **kwargs: Any) -> DraftInfo:
    text = "A generated draft. #Product"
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


def make_batch(platforms: Any, article: str, **kwargs: Any) -> BatchResult:
    return BatchResult(drafts=[make_draft(platform, article, **kwargs) for platform in platforms])


def no_condense(text: str) -> str:
    raise AssertionError("Condensing should not run for a short article.")


def test_rate_limiter_window_expires() -> None:
    limiter = RateLimiter()
    assert limiter.check("1.2.3.4", limit=2, window_seconds=60, now=100.0) == (True, 0)
    assert limiter.check("1.2.3.4", limit=2, window_seconds=60, now=101.0) == (True, 0)
    allowed, retry_after = limiter.check(
        "1.2.3.4", limit=2, window_seconds=60, now=102.0
    )
    assert not allowed
    assert 0 < retry_after <= 60
    # A different key has its own window.
    assert limiter.check("5.6.7.8", limit=2, window_seconds=60, now=102.0) == (True, 0)
    # After the window passes, the first key is allowed again.
    assert limiter.check("1.2.3.4", limit=2, window_seconds=60, now=161.0) == (True, 0)


def test_eleventh_generate_request_is_rate_limited(client: TestClient) -> None:
    rate_limiter.reset()
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: make_batch,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        for _ in range(10):
            response = client.post(
                "/api/generate",
                json={"article_text": ARTICLE_TEXT, "platforms": ["x"]},
            )
            assert response.status_code == 200

        response = client.post(
            "/api/generate",
            json={"article_text": ARTICLE_TEXT, "platforms": ["x"]},
        )

    assert response.status_code == 429
    body = response.json()["error"]
    assert body["code"] == "RATE_LIMITED"
    assert body["request_id"] == response.headers["X-Request-ID"]
    retry_after = int(response.headers["Retry-After"])
    assert 0 < retry_after <= 600

    # Health is never rate limited.
    health = client.get("/api/health")
    assert health.status_code == 200


def test_oversized_body_returns_413(client: TestClient) -> None:
    # 150k article chars exceeds the 1MB cap? No: it trips the article cap;
    # either path must be a 413, never a generation attempt.
    generator_calls: list[Any] = []

    def generator(platforms: Any, article: str, **kwargs: Any) -> BatchResult:
        generator_calls.append(platforms)
        return make_batch(platforms, article, **kwargs)

    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"article_text": "word " * 30_000, "platforms": ["x"]},
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "ARTICLE_TOO_LONG"
    assert generator_calls == []


def test_body_over_middleware_cap_returns_413(client: TestClient) -> None:
    # >1MB of JSON must be rejected by the body-size middleware itself.
    response = client.post(
        "/api/generate",
        json={
            "article_text": ARTICLE_TEXT,
            "platforms": ["x"],
            "previous_draft_padding": "x" * 1_100_000,
        },
    )
    # Unknown fields are ignored by the schema, but the byte cap fires first.
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "ARTICLE_TOO_LONG"
