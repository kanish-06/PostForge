"""Turn one platform prompt into a cleaned, counted, copy-ready draft."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.models.schemas import PLATFORM_INFO, DraftInfo, Platform
from app.prompts.condense_prompt import build_length_repair_prompt
from app.prompts.platform_prompts import PLATFORM_LABELS, build_platform_prompt, prompt_inputs
from app.services.errors import EmptyDraftError
from app.services.llm import build_chain, invoke_chain
from app.utils.text import (
    extract_hashtags,
    normalize_draft_whitespace,
    strip_code_fences,
    strip_html,
    strip_leading_label,
    strip_urls,
)

X_URL_CHARS = 23
X_SAFETY_BUFFER = 20
URL_SEPARATOR = "\n\n"
WARNING_HASHTAG_COUNT = "HASHTAG_COUNT_OUT_OF_RANGE"
WARNING_OVER_LIMIT = "OVER_LIMIT"


def clean_draft_text(raw: Any) -> str:
    """Strip fences, HTML, labels, URLs, and stray whitespace from model output."""

    if raw is None:
        return ""
    text = strip_code_fences(str(raw))
    text = strip_html(text)
    text = strip_leading_label(text)
    text = strip_urls(text)
    return normalize_draft_whitespace(text)


def append_source_url(
    platform: Platform,
    text: str,
    source_url: str | None,
) -> tuple[str, bool]:
    """Append the source link only when it fits; Instagram never gets links."""

    if not source_url or platform is Platform.INSTAGRAM:
        return text, False

    info = PLATFORM_INFO[platform]
    candidate = f"{text}{URL_SEPARATOR}{source_url}"
    if len(candidate) > info.max_chars:
        return text, False

    if platform is Platform.X:
        effective = (
            len(text)
            + len(URL_SEPARATOR)
            + min(len(source_url), X_URL_CHARS)
            + X_SAFETY_BUFFER
        )
        if effective > info.max_chars:
            return text, False

    return candidate, True


def remove_source_url(text: str, source_url: str | None) -> str:
    """Drop the appended source link before a length-repair attempt."""

    if not source_url:
        return text
    suffix = f"{URL_SEPARATOR}{source_url}"
    if text.endswith(suffix):
        return text[: -len(suffix)].rstrip()
    return text


def generate_draft(
    platform: Platform,
    article: str,
    *,
    title: str = "",
    source_url: str | None = None,
    previous_draft: str | None = None,
    temperature: float | None = None,
    chain: Any | None = None,
    repair_chain: Any | None = None,
    settings: Settings | None = None,
) -> DraftInfo:
    """Generate one draft, repairing length once if needed.

    ``chain`` and ``repair_chain`` are injected in tests; production callers get
    chains built from settings. No network call happens when they are supplied.
    """

    info = PLATFORM_INFO[platform]
    draft_chain = chain or build_chain(
        build_platform_prompt(platform),
        settings=settings,
        temperature=temperature,
    )

    inputs = prompt_inputs(
        platform,
        article=article,
        title=title,
        source_url=source_url,
        previous_draft=previous_draft,
    )
    text = clean_draft_text(invoke_chain(draft_chain, inputs))
    if not text:
        raise EmptyDraftError()

    text, url_included = append_source_url(platform, text, source_url)
    warnings: list[str] = []

    if len(text) > info.max_chars:
        if url_included:
            text = remove_source_url(text, source_url)
            url_included = False

        repaired = _repair_length(
            platform,
            text,
            repair_chain=repair_chain,
            settings=settings,
        )
        if repaired:
            text = repaired

    over_limit = len(text) > info.max_chars
    if over_limit:
        warnings.append(WARNING_OVER_LIMIT)

    hashtag_source = remove_source_url(text, source_url) if url_included else text
    hashtags = extract_hashtags(hashtag_source)
    low, high = info.hashtags
    if not low <= len(hashtags) <= high:
        warnings.append(WARNING_HASHTAG_COUNT)

    return DraftInfo(
        platform=platform,
        text=text,
        char_count=len(text),
        limit=info.max_chars,
        over_limit=over_limit,
        hashtags=hashtags,
        source_url_included=url_included,
        warnings=warnings,
    )


def _repair_length(
    platform: Platform,
    text: str,
    *,
    repair_chain: Any | None,
    settings: Settings | None,
) -> str:
    """Run the single allowed shorten pass; return empty text if the model did not answer."""

    info = PLATFORM_INFO[platform]
    chain = repair_chain or build_chain(
        build_length_repair_prompt(),
        settings=settings,
        temperature=0.3,
    )
    result = invoke_chain(
        chain,
        {
            "over_by": str(len(text) - info.max_chars),
            "platform": PLATFORM_LABELS[platform],
            "limit": str(info.max_chars),
            "target": str(info.target_chars[1]),
            "draft": text,
        },
    )
    return clean_draft_text(result)
