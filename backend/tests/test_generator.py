"""Generator tests with fake chains: cleaning, URL fitting, repair, hashtags."""

from __future__ import annotations

from typing import Any

import pytest

from app.models.schemas import Platform
from app.services.errors import EmptyDraftError
from app.services.generator import (
    WARNING_HASHTAG_COUNT,
    WARNING_OVER_LIMIT,
    clean_draft_text,
    generate_draft,
)

ARTICLE = (
    "Small teams ship faster because every decision has one owner. "
    "A short chain of command keeps feedback close to the work."
)
SOURCE_URL = "https://example.com/blog/why-small-teams-ship-faster"


class StaticChain:
    """A fake LCEL chain that returns queued responses and records inputs."""

    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def invoke(self, inputs: dict[str, Any]) -> str:
        self.calls.append(inputs)
        if not self.responses:
            raise AssertionError("The chain was invoked more times than expected.")
        return self.responses.pop(0)


class NeverCalledChain:
    def invoke(self, inputs: dict[str, Any]) -> str:
        raise AssertionError("This chain should not have been called.")


def make_draft(
    platform: Platform,
    output: str,
    *,
    repair_outputs: tuple[str, ...] = (),
    source_url: str | None = None,
    previous_draft: str | None = None,
) -> tuple[Any, StaticChain | NeverCalledChain]:
    chain = StaticChain(output)
    repair_chain = StaticChain(*repair_outputs) if repair_outputs else NeverCalledChain()
    draft = generate_draft(
        platform,
        ARTICLE,
        title="Why Small Teams Ship Faster",
        source_url=source_url,
        previous_draft=previous_draft,
        chain=chain,
        repair_chain=repair_chain,
    )
    return draft, repair_chain


def test_over_limit_x_draft_triggers_exactly_one_repair() -> None:
    long_text = "x" * 400
    draft, repair_chain = make_draft(Platform.X, long_text, repair_outputs=("y" * 200,))

    assert isinstance(repair_chain, StaticChain)
    assert len(repair_chain.calls) == 1
    assert repair_chain.calls[0]["draft"] == long_text
    assert repair_chain.calls[0]["limit"] == "280"
    assert draft.text == "y" * 200
    assert draft.over_limit is False
    assert WARNING_OVER_LIMIT not in draft.warnings


def test_fitting_x_draft_does_not_repair() -> None:
    draft, repair_chain = make_draft(Platform.X, "Small teams ship faster. #Product")

    assert isinstance(repair_chain, NeverCalledChain)
    assert draft.over_limit is False
    assert draft.char_count == len(draft.text)


def test_still_too_long_after_repair_is_flagged_not_truncated() -> None:
    draft, _ = make_draft(Platform.X, "x" * 400, repair_outputs=("y" * 300,))

    assert draft.text == "y" * 300
    assert draft.over_limit is True
    assert WARNING_OVER_LIMIT in draft.warnings


def test_x_source_url_that_fits_is_appended_and_counted_as_23_chars() -> None:
    draft, _ = make_draft(
        Platform.X,
        "Small teams ship faster because one owner decides. #Product",
        source_url=SOURCE_URL,
    )

    assert draft.source_url_included is True
    assert draft.text.endswith(SOURCE_URL)
    assert draft.over_limit is False


def test_x_source_url_that_does_not_fit_is_dropped() -> None:
    draft, _ = make_draft(Platform.X, "x" * 270, source_url=SOURCE_URL)

    assert draft.source_url_included is False
    assert SOURCE_URL not in draft.text
    assert len(draft.text) == 270


def test_linkedin_appends_a_fitting_url_and_instagram_never_does() -> None:
    linkedin, _ = make_draft(Platform.LINKEDIN, "A practical post. #Product #Teams #Work", source_url=SOURCE_URL)
    instagram, _ = make_draft(Platform.INSTAGRAM, "A warm caption. #Product #Teams #Work #Life #Build", source_url=SOURCE_URL)

    assert linkedin.source_url_included is True
    assert linkedin.text.endswith(SOURCE_URL)
    assert instagram.source_url_included is False
    assert SOURCE_URL not in instagram.text


def test_hashtags_are_deduplicated_case_insensitively() -> None:
    draft, _ = make_draft(Platform.X, "Ship faster. #AI #ai #Tech #AI")

    assert draft.hashtags == ["#AI", "#Tech"]


def test_a_url_fragment_is_not_reported_as_a_hashtag() -> None:
    url = "https://example.com/post#Section"
    draft, _ = make_draft(
        Platform.LINKEDIN,
        "A practical post. #Product #Teams #Work",
        source_url=url,
    )

    assert draft.source_url_included is True
    assert draft.text.endswith(url)
    assert draft.hashtags == ["#Product", "#Teams", "#Work"]


def test_out_of_range_hashtag_count_adds_a_warning() -> None:
    draft, _ = make_draft(Platform.INSTAGRAM, "A caption with no tags.")

    assert WARNING_HASHTAG_COUNT in draft.warnings
    assert draft.hashtags == []


def test_clean_draft_strips_fences_labels_html_and_model_urls() -> None:
    raw = "```text\nPost: Ship fast. <p>Read <b>this</b> https://evil.example/x #AI</p>\n```"

    assert clean_draft_text(raw) == "Ship fast. Read this #AI"


def test_empty_model_output_raises_empty_draft() -> None:
    with pytest.raises(EmptyDraftError):
        make_draft(Platform.X, "  ```  ```  ")


@pytest.mark.parametrize("platform", list(Platform))
def test_one_draft_per_platform_uses_its_own_limit(platform: Platform) -> None:
    draft, _ = make_draft(platform, "A perfectly reasonable draft.")

    assert draft.platform is platform
    assert draft.limit in {280, 3000, 2200}
    assert draft.char_count == len(draft.text)


def test_generate_draft_runs_through_a_real_lcel_chain_with_a_fake_model() -> None:
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from app.prompts.platform_prompts import build_platform_prompt
    from app.services.llm import build_chain

    chain = build_chain(
        build_platform_prompt(Platform.X),
        model=FakeListChatModel(responses=["```\nPost: Ship fast. #AI\n```"]),
    )
    draft = generate_draft(
        Platform.X,
        ARTICLE,
        chain=chain,
        repair_chain=NeverCalledChain(),
    )

    assert draft.text == "Ship fast. #AI"
    assert draft.hashtags == ["#AI"]


def test_previous_draft_is_passed_into_the_prompt() -> None:
    previous = "This was the earlier version."
    recorder = StaticChain("A fresh alternative with new structure.")
    draft = generate_draft(
        Platform.LINKEDIN,
        ARTICLE,
        previous_draft=previous,
        chain=recorder,
        repair_chain=NeverCalledChain(),
    )

    inputs = recorder.calls[0]
    assert "fresh alternative" in inputs["previous_draft_block"]
    assert previous in inputs["previous_draft_block"]
    assert draft.platform is Platform.LINKEDIN
