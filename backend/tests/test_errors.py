"""Error mapping, request IDs, and privacy tests for Phase D step 14."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.services.errors import (
    LLMAuthError,
    LLMRateLimitedError,
    LLMTimeoutError,
    ScrapeBlockedError,
    ScrapeTimeoutError,
)

ARTICLE_TEXT = (
    "This is the private article body that must never be echoed in an error "
    "response. It has enough characters to pass the minimum length check and "
    "contains details that are not safe to expose to a client."
)
SOURCE_URL = "https://example.com/blog/private-article"
SECRET = "test-placeholder-key"


@contextmanager
def dependency_overrides(mapping: dict[Any, Any]) -> Iterator[None]:
    app.dependency_overrides.update(mapping)
    try:
        yield
    finally:
        app.dependency_overrides.clear()


def echo_url(url: str) -> str:
    return url


def no_condense(text: str) -> str:
    raise AssertionError("Condensing should not run for a short article.")


def raising_scraper(exc: Exception):
    def scrape(url: str) -> None:
        raise exc

    return scrape


class RaisingGenerator:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def __call__(self, platforms: Any, article: str, **kwargs: Any) -> None:
        raise self.exc


def assert_error(
    response: Any,
    *,
    status: int,
    code: str,
) -> None:
    assert response.status_code == status
    body = response.json()["error"]
    assert body["code"] == code
    assert body["request_id"]
    assert response.headers["X-Request-ID"] == body["request_id"]
    assert SECRET not in response.text
    assert "private article body" not in response.text


def test_scrape_403_returns_blocked_error_envelope() -> None:
    with TestClient(app) as client:
        with dependency_overrides(
            {
                routes.get_url_validator: lambda: echo_url,
                routes.get_scraper: lambda: raising_scraper(ScrapeBlockedError()),
            }
        ):
            response = client.post(
                "/api/generate",
                json={"url": SOURCE_URL, "platforms": ["x"]},
            )

    assert_error(response, status=422, code="SCRAPE_BLOCKED")
    assert response.json()["error"]["details"] == {"fallback": "paste_text"}


def test_scrape_timeout_returns_504() -> None:
    with TestClient(app) as client:
        with dependency_overrides(
            {
                routes.get_url_validator: lambda: echo_url,
                routes.get_scraper: lambda: raising_scraper(ScrapeTimeoutError()),
            }
        ):
            response = client.post(
                "/api/generate",
                json={"url": SOURCE_URL, "platforms": ["x"]},
            )

    assert_error(response, status=504, code="SCRAPE_TIMEOUT")


def test_llm_rate_limit_returns_429() -> None:
    with TestClient(app) as client:
        with dependency_overrides(
            {
                routes.get_batch_draft_generator: lambda: RaisingGenerator(LLMRateLimitedError()),
                routes.get_condenser: lambda: no_condense,
            }
        ):
            response = client.post(
                "/api/generate",
                json={"article_text": ARTICLE_TEXT, "platforms": ["x"]},
            )

    assert_error(response, status=429, code="LLM_RATE_LIMITED")


def test_llm_auth_error_returns_502_without_provider_details() -> None:
    with TestClient(app) as client:
        with dependency_overrides(
            {
                routes.get_batch_draft_generator: lambda: RaisingGenerator(LLMAuthError()),
                routes.get_condenser: lambda: no_condense,
            }
        ):
            response = client.post(
                "/api/generate",
                json={"article_text": ARTICLE_TEXT, "platforms": ["x"]},
            )

    assert_error(response, status=502, code="LLM_AUTH_ERROR")


def test_llm_timeout_returns_504() -> None:
    with TestClient(app) as client:
        with dependency_overrides(
            {
                routes.get_batch_draft_generator: lambda: RaisingGenerator(LLMTimeoutError()),
                routes.get_condenser: lambda: no_condense,
            }
        ):
            response = client.post(
                "/api/generate",
                json={"article_text": ARTICLE_TEXT, "platforms": ["x"]},
            )

    assert_error(response, status=504, code="LLM_TIMEOUT")


def test_unexpected_error_returns_generic_500_and_keeps_request_id() -> None:
    leaky_error = RuntimeError(f"{ARTICLE_TEXT} and the key {SECRET}")
    with TestClient(app, raise_server_exceptions=False) as client:
        with dependency_overrides(
            {
                routes.get_batch_draft_generator: lambda: RaisingGenerator(leaky_error),
                routes.get_condenser: lambda: no_condense,
            }
        ):
            response = client.post(
                "/api/generate",
                json={"article_text": ARTICLE_TEXT, "platforms": ["x"]},
            )

    assert_error(response, status=500, code="INTERNAL_ERROR")
    assert response.json()["error"]["message"] == "Something went wrong. Please try again."


def test_every_response_has_a_request_id_header() -> None:
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
