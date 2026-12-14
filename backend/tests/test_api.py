"""API contract tests."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import json
from functools import partial
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.models.schemas import (
    PLATFORM_INFO,
    DraftInfo,
    Platform,
    PlatformErrorInfo,
    PointOfView,
    Tone,
)
from app.services.errors import LLMRateLimitedError
from app.services.generator import BatchResult, generate_drafts_batch
from app.services.scraper import ScrapedPage

ARTICLE_TEXT = (
    "Small teams ship faster because every decision has one owner. "
    "A short chain of command keeps feedback close to the work, so fewer "
    "handoffs stand between an idea and a release. That is the real advantage."
)
SOURCE_URL = "https://example.com/blog/why-small-teams-ship-faster"


@contextmanager
def dependency_overrides(mapping: dict[Any, Any]) -> Iterator[None]:
    app.dependency_overrides.update(mapping)
    try:
        yield
    finally:
        app.dependency_overrides.clear()


def make_draft(platform: Platform, text: str = "A generated draft. #Product") -> DraftInfo:
    info = PLATFORM_INFO[platform]
    return DraftInfo(
        platform=platform,
        text=text,
        char_count=len(text),
        limit=info.max_chars,
        over_limit=False,
        hashtags=["#Product"],
        source_url_included=False,
        warnings=[],
    )


class RecordingGenerator:
    def __init__(self, fail_platforms: set[Platform] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_platforms = fail_platforms or set()

    def __call__(self, platform: Platform, article: str, **kwargs: Any) -> DraftInfo:
        self.calls.append({"platform": platform, "article": article, **kwargs})
        if platform in self.fail_platforms:
            raise LLMRateLimitedError()
        return make_draft(platform, f"{platform.value.title()} draft. #Product")


class RecordingBatchGenerator:
    """Fake one-call batch generator: fails chosen platforms, succeeds others."""

    def __init__(self, fail_platforms: set[Platform] | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_platforms = fail_platforms or set()

    def __call__(self, platforms: Any, article: str, **kwargs: Any) -> BatchResult:
        self.calls.append({"platforms": list(platforms), "article": article, **kwargs})
        drafts, errors, failures = [], [], []
        for platform in platforms:
            if platform in self.fail_platforms:
                exc = LLMRateLimitedError()
                errors.append(PlatformErrorInfo(platform=platform, code=exc.code, message=exc.message))
                failures.append(exc)
            else:
                drafts.append(make_draft(platform, f"{platform.value.title()} draft. #Product"))
        return BatchResult(drafts=drafts, errors=errors, failures=failures)


class RecordingScraper:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str) -> ScrapedPage:
        self.urls.append(url)
        return ScrapedPage(url=url, title="Why Small Teams Ship Faster", text=ARTICLE_TEXT)


class FakeChain:
    def __init__(self, text: str) -> None:
        self.text = text

    def invoke(self, inputs: dict[str, Any]) -> str:
        return self.text


def echo_url(url: str) -> str:
    return url


def no_condense(text: str) -> str:
    raise AssertionError("Condensing should not run for a short article.")


def explode(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("This dependency must not be called for pasted text.")


def test_platforms_returns_metadata_in_display_order(client: TestClient) -> None:
    response = client.get("/api/platforms")

    assert response.status_code == 200
    platforms = response.json()["platforms"]
    assert [platform["id"] for platform in platforms] == ["x", "linkedin", "instagram"]
    assert platforms[0] == {
        "id": "x",
        "label": "X",
        "max_chars": 280,
        "target_chars": [180, 260],
        "hashtags": [1, 2],
    }
    assert platforms[1]["max_chars"] == 3000
    assert platforms[2]["hashtags"] == [5, 8]


def test_invalid_platforms_return_422(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={
            "url": "https://example.com/article",
            "article_text": None,
            "platforms": ["myspace"],
        },
    )

    assert response.status_code == 422


def test_duplicate_platforms_return_422(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={
            "url": "https://example.com/article",
            "article_text": None,
            "platforms": ["x", "x"],
        },
    )

    assert response.status_code == 422


def test_openapi_exposes_contracts(client: TestClient) -> None:
    openapi = client.get("/openapi.json").json()

    assert "/api/platforms" in openapi["paths"]
    assert "GenerateRequest" in openapi["components"]["schemas"]
    assert "GenerateResponse" in openapi["components"]["schemas"]
    assert "PlatformsResponse" in openapi["components"]["schemas"]
    assert "ErrorResponse" in openapi["components"]["schemas"]


def test_generate_with_pasted_text_returns_one_draft_per_platform(
    client: TestClient,
) -> None:
    generator = RecordingBatchGenerator()
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"article_text": ARTICLE_TEXT, "platforms": ["x", "linkedin"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["request_id"]
    assert body["source"] == {"type": "text", "url": None, "title": "Pasted article"}
    assert body["article"]["condensed"] is False
    assert body["article"]["char_count"] == len(body["article"]["text"])
    assert [draft["platform"] for draft in body["drafts"]] == ["x", "linkedin"]
    assert body["errors"] == []
    assert len(generator.calls) == 1  # one batch call for all platforms
    assert generator.calls[0]["platforms"] == [Platform.X, Platform.LINKEDIN]
    assert generator.calls[0]["article"] == body["article"]["text"]
    # Defaults behave as before: neutral tone, summary point of view, no take.
    assert generator.calls[0]["tone"] == Tone.NEUTRAL
    assert generator.calls[0]["point_of_view"] == PointOfView.SUMMARY
    assert generator.calls[0]["your_take"] is None


def test_generate_with_pasted_text_and_source_url_links_without_fetching(
    client: TestClient,
) -> None:
    scraper = RecordingScraper()
    generator = partial(
        generate_drafts_batch,
        chain=FakeChain(
            json.dumps({"linkedin": "A short draft for pasted text. #Product #Teams #Work"})
        ),
    )
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
            routes.get_scraper: lambda: scraper,
            routes.get_url_validator: lambda: explode,
        }
    ):
        response = client.post(
            "/api/generate",
            json={
                "article_text": ARTICLE_TEXT,
                "source_url": SOURCE_URL,
                "platforms": ["linkedin"],
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == {
        "type": "text",
        "url": SOURCE_URL,
        "title": "Pasted article",
    }
    assert scraper.urls == []
    assert body["drafts"][0]["source_url_included"] is True
    assert body["drafts"][0]["text"].endswith(SOURCE_URL)


@pytest.mark.parametrize(
    "bad_source_url",
    [
        "",
        "example.com/post",
        "ftp://example.com/post",
        "javascript:alert(1)",
        "http://user:pass@example.com/post",
        "https://example.com/a b",
        "https://example.com/a\\b",
    ],
)
def test_generate_rejects_a_non_http_source_url(
    client: TestClient, bad_source_url: str
) -> None:
    response = client.post(
        "/api/generate",
        json={
            "article_text": ARTICLE_TEXT,
            "source_url": bad_source_url,
            "platforms": ["x"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_generate_rejects_source_url_when_url_is_provided(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={"url": SOURCE_URL, "source_url": SOURCE_URL, "platforms": ["x"]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_generate_rejects_an_overlong_source_url(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={
            "article_text": ARTICLE_TEXT,
            "source_url": "https://example.com/" + ("a" * 2048),
            "platforms": ["x"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_regenerate_rejects_a_non_http_source_url(client: TestClient) -> None:
    response = client.post(
        "/api/regenerate",
        json={
            "article_text": ARTICLE_TEXT,
            "platform": "x",
            "source_url": "javascript:alert(1)",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_generate_condenses_a_long_article_before_generating(
    client: TestClient,
) -> None:
    long_text = "word " * 2000
    condense_calls: list[str] = []

    def fake_condense(text: str) -> str:
        condense_calls.append(text)
        return "Short factual notes from the long article. " * 10

    generator = RecordingBatchGenerator()
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: fake_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"article_text": long_text, "platforms": ["x"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert len(condense_calls) == 1
    assert body["article"]["condensed"] is True
    assert body["article"]["original_char_count"] > 8_000
    assert len(body["article"]["text"]) <= 8_000
    assert generator.calls[0]["article"] == body["article"]["text"]


def test_generate_with_url_uses_the_mocked_scraper(client: TestClient) -> None:
    generator = RecordingBatchGenerator()
    scraper = RecordingScraper()
    with dependency_overrides(
        {
            routes.get_url_validator: lambda: echo_url,
            routes.get_scraper: lambda: scraper,
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"url": SOURCE_URL, "platforms": ["x"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == {
        "type": "url",
        "url": SOURCE_URL,
        "title": "Why Small Teams Ship Faster",
    }
    assert scraper.urls == [SOURCE_URL]
    assert len(body["drafts"]) == 1
    assert generator.calls[0]["source_url"] == SOURCE_URL


def test_generate_with_both_sources_returns_400(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={"url": SOURCE_URL, "article_text": ARTICLE_TEXT, "platforms": ["x"]},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BOTH_SOURCES"


def test_generate_without_sources_returns_400(client: TestClient) -> None:
    response = client.post("/api/generate", json={"platforms": ["x"]})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "MISSING_SOURCE"


def test_generate_without_platforms_returns_400(client: TestClient) -> None:
    response = client.post(
        "/api/generate",
        json={"article_text": ARTICLE_TEXT, "platforms": []},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_generate_returns_partial_success_with_a_platform_error(
    client: TestClient,
) -> None:
    generator = RecordingBatchGenerator(fail_platforms={Platform.INSTAGRAM})
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"article_text": ARTICLE_TEXT, "platforms": ["x", "instagram"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert [draft["platform"] for draft in body["drafts"]] == ["x"]
    assert body["errors"][0]["platform"] == "instagram"
    assert body["errors"][0]["code"] == "LLM_RATE_LIMITED"
    assert "rate-limiting" in body["errors"][0]["message"]
    assert "test-placeholder-key" not in response.text


def test_generate_with_all_platforms_failing_returns_the_first_error(
    client: TestClient,
) -> None:
    generator = RecordingBatchGenerator(fail_platforms={Platform.X, Platform.LINKEDIN})
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={"article_text": ARTICLE_TEXT, "platforms": ["x", "linkedin"]},
        )

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "LLM_RATE_LIMITED"
    assert response.json()["error"]["request_id"]


def test_generate_passes_tone_point_of_view_and_your_take_through(client: TestClient) -> None:
    generator = RecordingBatchGenerator()
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: generator,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        response = client.post(
            "/api/generate",
            json={
                "article_text": ARTICLE_TEXT,
                "platforms": ["x"],
                "tone": "casual",
                "point_of_view": "shared",
                "your_take": "  Worth sharing with my team.  ",
            },
        )

    assert response.status_code == 200
    assert generator.calls[0]["tone"] == Tone.CASUAL
    assert generator.calls[0]["point_of_view"] == PointOfView.SHARED
    assert generator.calls[0]["your_take"] == "Worth sharing with my team."


PROFILE_PAYLOAD = {
    "tone": "Warm and direct",
    "sentence_length": "Mostly short sentences",
    "formatting_habits": ["Short paragraphs"],
    "emoji_use": "Rarely, at most one",
    "hashtag_use": "Two or three topical tags at the end",
    "typical_openings": ["A plainspoken observation"],
    "typical_endings": ["A short takeaway"],
    "favoured_words": ["plainly"],
}


def test_generate_and_regenerate_pass_voice_profile_and_banned_words(client: TestClient) -> None:
    batch = RecordingBatchGenerator()
    single = RecordingGenerator()
    with dependency_overrides(
        {
            routes.get_batch_draft_generator: lambda: batch,
            routes.get_draft_generator: lambda: single,
            routes.get_condenser: lambda: no_condense,
        }
    ):
        generated = client.post(
            "/api/generate",
            json={
                "article_text": ARTICLE_TEXT,
                "platforms": ["x"],
                "voice_profile": PROFILE_PAYLOAD,
                "banned_words": ["delve", "robust"],
            },
        )
        regenerated = client.post(
            "/api/regenerate",
            json={
                "article_text": ARTICLE_TEXT,
                "platform": "x",
                "voice_profile": PROFILE_PAYLOAD,
                "banned_words": ["delve"],
            },
        )

    assert generated.status_code == 200
    assert regenerated.status_code == 200
    assert batch.calls[0]["voice_profile"].tone == "Warm and direct"
    assert batch.calls[0]["banned_words"] == ["delve", "robust"]
    assert single.calls[0]["voice_profile"].tone == "Warm and direct"
    assert single.calls[0]["banned_words"] == ["delve"]


def test_regenerate_passes_tone_point_of_view_and_your_take_through(client: TestClient) -> None:
    generator = RecordingGenerator()
    with dependency_overrides({routes.get_draft_generator: lambda: generator}):
        response = client.post(
            "/api/regenerate",
            json={
                "article_text": ARTICLE_TEXT,
                "platform": "x",
                "tone": "opinionated",
                "point_of_view": "own",
                "your_take": "I tested this myself.",
            },
        )

    assert response.status_code == 200
    assert generator.calls[0]["tone"] == Tone.OPINIONATED
    assert generator.calls[0]["point_of_view"] == PointOfView.OWN
    assert generator.calls[0]["your_take"] == "I tested this myself."


@pytest.mark.parametrize(
    ("payload", "path"),
    [
        ({"tone": "rude"}, "/api/generate"),
        ({"point_of_view": "mine"}, "/api/generate"),
        ({"tone": "rude"}, "/api/regenerate"),
        ({"point_of_view": "mine"}, "/api/regenerate"),
        ({"your_take": "x" * 501}, "/api/generate"),
        ({"your_take": "x" * 501}, "/api/regenerate"),
    ],
)
def test_generate_and_regenerate_reject_invalid_style_options(
    client: TestClient, payload: dict, path: str
) -> None:
    body: dict = {"platforms": ["x"]} if path.endswith("generate") else {"platform": "x"}
    body["article_text"] = ARTICLE_TEXT
    body.update(payload)

    response = client.post(path, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_regenerate_returns_exactly_one_new_draft_without_scraping(
    client: TestClient,
) -> None:
    generator = RecordingGenerator()
    previous = "The old draft opened with a completely different sentence."
    with dependency_overrides(
        {
            routes.get_draft_generator: lambda: generator,
            routes.get_scraper: lambda: explode,
            routes.get_url_validator: lambda: explode,
        }
    ):
        response = client.post(
            "/api/regenerate",
            json={
                "article_text": ARTICLE_TEXT,
                "platform": "linkedin",
                "source_url": SOURCE_URL,
                "previous_draft": previous,
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["request_id"]
    assert isinstance(body["draft"], dict)
    assert body["draft"]["platform"] == "linkedin"
    assert body["draft"]["text"] != previous
    assert len(generator.calls) == 1
    assert generator.calls[0]["previous_draft"] == previous
    assert generator.calls[0]["temperature"] == 0.9
    assert generator.calls[0]["source_url"] == SOURCE_URL


def test_regenerate_with_an_invalid_platform_returns_422(client: TestClient) -> None:
    response = client.post(
        "/api/regenerate",
        json={"article_text": ARTICLE_TEXT, "platform": "myspace"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"
