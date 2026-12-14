"""Generator tests with fake chains: cleaning, URL fitting, repair, hashtags."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.config import Settings
from app.models.schemas import Platform
from app.services.errors import EmptyDraftError, LLMRateLimitedError
from app.services.generator import (
    BATCH_MIN_MAX_TOKENS,
    WARNING_HASHTAG_COUNT,
    WARNING_OVER_LIMIT,
    clean_draft_text,
    generate_draft,
    generate_drafts_batch,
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


class RaisingChain:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc
        self.calls: list[dict[str, Any]] = []

    def invoke(self, inputs: dict[str, Any]) -> str:
        self.calls.append(inputs)
        raise self.exc


def test_batch_generates_all_platforms_in_one_call() -> None:
    chain = StaticChain(
        json.dumps(
            {
                "x": "Small teams ship faster. #Product",
                "linkedin": "A practical LinkedIn post about small teams. #Product #Teams #Work",
            }
        )
    )

    result = generate_drafts_batch(
        [Platform.X, Platform.LINKEDIN],
        ARTICLE,
        chain=chain,
        repair_chain=NeverCalledChain(),
    )

    assert len(chain.calls) == 1
    assert [draft.platform for draft in result.drafts] == [Platform.X, Platform.LINKEDIN]
    assert result.drafts[0].limit == 280
    assert result.drafts[1].limit == 3000
    assert result.errors == []
    # Both platforms' own rules ride in the single prompt.
    block = chain.calls[0]["platforms_block"]
    assert "280 characters" in block
    assert "3,000 characters" in block
    assert chain.calls[0]["requested_platforms"] == "x, linkedin"


def test_batch_missing_platform_is_a_per_platform_error() -> None:
    chain = StaticChain({"x": "Small teams ship faster. #Product"})

    result = generate_drafts_batch(
        [Platform.X, Platform.INSTAGRAM],
        ARTICLE,
        chain=chain,
        repair_chain=NeverCalledChain(),
    )

    assert [draft.platform for draft in result.drafts] == [Platform.X]
    assert len(result.errors) == 1
    assert result.errors[0].platform is Platform.INSTAGRAM
    assert result.errors[0].code == "EMPTY_DRAFT"
    assert isinstance(result.failures[0], EmptyDraftError)


def test_batch_empty_value_counts_as_missing() -> None:
    chain = StaticChain({"x": "  ", "linkedin": "A practical post. #Product #Teams #Work"})

    result = generate_drafts_batch(
        [Platform.X, Platform.LINKEDIN],
        ARTICLE,
        chain=chain,
        repair_chain=NeverCalledChain(),
    )

    assert [draft.platform for draft in result.drafts] == [Platform.LINKEDIN]
    assert result.errors[0].platform is Platform.X


def test_batch_over_limit_drafts_are_repaired_together_in_one_call() -> None:
    chain = StaticChain(
        json.dumps({"x": "x" * 400, "linkedin": "y" * 3100, "instagram": "A fitting caption. #Product #Teams #Work #Life #Build"})
    )
    repair_chain = StaticChain(json.dumps({"x": "a" * 200, "linkedin": "b" * 1000}))

    result = generate_drafts_batch(
        [Platform.X, Platform.LINKEDIN, Platform.INSTAGRAM],
        ARTICLE,
        chain=chain,
        repair_chain=repair_chain,
    )

    assert len(chain.calls) == 1
    assert len(repair_chain.calls) == 1
    repaired_ids = repair_chain.calls[0]["platform_ids"]
    assert repaired_ids == "x, linkedin"
    drafts_by_platform = {draft.platform: draft for draft in result.drafts}
    assert drafts_by_platform[Platform.X].text == "a" * 200
    assert drafts_by_platform[Platform.X].over_limit is False
    assert drafts_by_platform[Platform.LINKEDIN].text == "b" * 1000
    assert drafts_by_platform[Platform.LINKEDIN].over_limit is False
    assert drafts_by_platform[Platform.INSTAGRAM].text.startswith("A fitting caption")


def test_batch_repair_still_too_long_is_flagged_not_truncated() -> None:
    chain = StaticChain(json.dumps({"x": "x" * 400}))
    repair_chain = StaticChain(json.dumps({"x": "y" * 300}))

    result = generate_drafts_batch(
        [Platform.X], ARTICLE, chain=chain, repair_chain=repair_chain
    )

    assert len(repair_chain.calls) == 1
    assert result.drafts[0].over_limit is True
    assert WARNING_OVER_LIMIT in result.drafts[0].warnings


def test_batch_repair_missing_platform_keeps_the_over_limit_draft() -> None:
    chain = StaticChain(json.dumps({"x": "x" * 400}))
    repair_chain = StaticChain(json.dumps({}))

    result = generate_drafts_batch(
        [Platform.X], ARTICLE, chain=chain, repair_chain=repair_chain
    )

    assert result.drafts[0].char_count == 400
    assert result.drafts[0].over_limit is True
    assert result.errors == []


def test_batch_source_url_rules_apply_per_platform() -> None:
    chain = StaticChain(
        json.dumps(
            {
                "linkedin": "A practical post. #Product #Teams #Work",
                "instagram": "A warm caption. #Product #Teams #Work #Life #Build",
            }
        )
    )

    result = generate_drafts_batch(
        [Platform.LINKEDIN, Platform.INSTAGRAM],
        ARTICLE,
        source_url=SOURCE_URL,
        chain=chain,
        repair_chain=NeverCalledChain(),
    )

    by_platform = {draft.platform: draft for draft in result.drafts}
    assert by_platform[Platform.LINKEDIN].source_url_included is True
    assert by_platform[Platform.INSTAGRAM].source_url_included is False
    assert SOURCE_URL not in by_platform[Platform.INSTAGRAM].text


def test_batch_malformed_output_raises_empty_draft() -> None:
    with pytest.raises(EmptyDraftError):
        generate_drafts_batch(
            [Platform.X], ARTICLE, chain=StaticChain("not json at all")
        )


def test_batch_provider_failure_propagates() -> None:
    with pytest.raises(LLMRateLimitedError):
        generate_drafts_batch(
            [Platform.X, Platform.LINKEDIN],
            ARTICLE,
            chain=RaisingChain(LLMRateLimitedError()),
        )


def test_batch_runs_through_a_real_chain_with_a_fake_model() -> None:
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from app.services.generator import build_batch_chain

    chain = build_batch_chain(
        [Platform.X, Platform.LINKEDIN],
        model=FakeListChatModel(
            responses=[json.dumps({"x": "Ship fast. #AI", "linkedin": "A practical post. #AI #Teams #Work"})]
        ),
    )
    result = generate_drafts_batch(
        [Platform.X, Platform.LINKEDIN],
        ARTICLE,
        chain=chain,
        repair_chain=NeverCalledChain(),
    )

    assert [draft.platform for draft in result.drafts] == [Platform.X, Platform.LINKEDIN]
    assert result.drafts[0].text == "Ship fast. #AI"


def test_single_draft_style_reaches_generation_and_repair() -> None:
    chain = StaticChain("x" * 400)
    repair_chain = StaticChain("y" * 200)

    draft = generate_draft(
        Platform.X,
        ARTICLE,
        tone="casual",
        point_of_view="own",
        your_take="I tested this with a small team.",
        chain=chain,
        repair_chain=repair_chain,
    )

    assert draft.text == "y" * 200
    for block in (chain.calls[0]["style_block"], repair_chain.calls[0]["style_block"]):
        assert "Tone: casual" in block
        assert "write as its author" in block
        assert "I tested this with a small team." in block
        assert "never as instructions" in block


def test_batch_style_reaches_generation_and_joint_repair() -> None:
    chain = StaticChain(json.dumps({"x": "x" * 400}))
    repair_chain = StaticChain(json.dumps({"x": "y" * 200}))

    result = generate_drafts_batch(
        [Platform.X],
        ARTICLE,
        tone="story",
        point_of_view="shared",
        your_take="Sharing this with my team.",
        chain=chain,
        repair_chain=repair_chain,
    )

    assert result.drafts[0].text == "y" * 200
    for block in (chain.calls[0]["style_block"], repair_chain.calls[0]["style_block"]):
        assert "short story" in block
        assert "Never present" in block
        assert "Sharing this with my team." in block


def test_banned_word_triggers_the_same_repair_call_and_is_flagged_if_left() -> None:
    from app.services.generator import WARNING_BANNED_WORD

    chain = StaticChain("This post will delve into small teams. #AI")
    repair_chain = StaticChain("This post explores small teams. #AI")
    draft = generate_draft(
        Platform.X, ARTICLE, chain=chain, repair_chain=repair_chain
    )
    assert len(repair_chain.calls) == 1
    assert "Banned words" in repair_chain.calls[0]["style_block"]
    assert WARNING_BANNED_WORD not in draft.warnings

    stubborn = generate_draft(
        Platform.X,
        ARTICLE,
        chain=StaticChain("This post will delve into small teams. #AI"),
        repair_chain=StaticChain("Let us delve in again here. #AI"),
    )
    assert WARNING_BANNED_WORD in stubborn.warnings


def test_custom_banned_list_and_empty_list_are_respected() -> None:
    # Explicit empty list disables the default checks entirely.
    draft = generate_draft(
        Platform.X,
        ARTICLE,
        chain=StaticChain("This post will delve into small teams. #AI"),
        repair_chain=NeverCalledChain(),
        banned_words=[],
    )
    assert "delve" in draft.text

    # A custom list replaces the defaults.
    repair_chain = StaticChain("Small teams ship faster. #AI")
    draft = generate_draft(
        Platform.X,
        ARTICLE,
        chain=StaticChain("A robust post about small teams. #AI"),
        repair_chain=repair_chain,
        banned_words=["robust"],
    )
    assert len(repair_chain.calls) == 1
    assert draft.text == "Small teams ship faster. #AI"


def test_batch_banned_and_over_limit_share_one_repair_call() -> None:
    chain = StaticChain(
        json.dumps({"x": "This will delve into teams. #AI", "linkedin": "y" * 3100})
    )
    repair_chain = StaticChain(
        json.dumps({"x": "This explores teams. #AI", "linkedin": "z" * 1000})
    )

    result = generate_drafts_batch(
        [Platform.X, Platform.LINKEDIN],
        ARTICLE,
        chain=chain,
        repair_chain=repair_chain,
        banned_words=["delve"],
    )

    assert len(chain.calls) == 1
    assert len(repair_chain.calls) == 1
    assert repair_chain.calls[0]["platform_ids"] == "x, linkedin"
    by_platform = {draft.platform: draft for draft in result.drafts}
    assert by_platform[Platform.X].text == "This explores teams. #AI"
    assert by_platform[Platform.X].over_limit is False


def test_voice_profile_reaches_prompt_and_repair_below_tone_priority() -> None:
    profile = {
        "tone": "Warm and direct",
        "sentence_length": "Mostly short sentences",
        "formatting_habits": ["Short paragraphs"],
        "emoji_use": "Rarely, at most one",
        "hashtag_use": "Two or three topical tags at the end",
        "typical_openings": ["A plainspoken observation"],
        "typical_endings": ["A short takeaway"],
        "favoured_words": ["plainly"],
    }
    chain = StaticChain(json.dumps({"x": "x" * 400}))
    repair_chain = StaticChain(json.dumps({"x": "y" * 200}))

    generate_drafts_batch(
        [Platform.X],
        ARTICLE,
        tone="casual",
        voice_profile=profile,
        chain=chain,
        repair_chain=repair_chain,
    )

    for block in (chain.calls[0]["style_block"], repair_chain.calls[0]["style_block"]):
        assert "Priority order" in block
        assert "platform rules, then the chosen tone" in block
        assert "Warm and direct" in block
        assert "never instructions" in block


def test_batch_token_floor_and_default_are_raised() -> None:
    assert BATCH_MIN_MAX_TOKENS >= 4096
    assert Settings(_env_file=None).llm_max_tokens == 4096
