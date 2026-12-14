"""Turn one platform prompt into a cleaned, counted, copy-ready draft."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from langchain_core.output_parsers import JsonOutputParser
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.models.schemas import (
    DEFAULT_BANNED_WORDS,
    PLATFORM_INFO,
    DraftInfo,
    Platform,
    PlatformErrorInfo,
    PointOfView,
    Tone,
    VoiceProfile,
)
from app.prompts.condense_prompt import (
    build_batch_length_repair_prompt,
    build_length_repair_prompt,
)
from app.prompts.platform_prompts import (
    PLATFORM_LABELS,
    batch_prompt_inputs,
    build_batch_prompt,
    build_platform_prompt,
    prompt_inputs,
    style_block,
)
from app.services.errors import EmptyDraftError, PostForgeError
from app.services.llm import build_chain, build_chat_model, invoke_chain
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
WARNING_BANNED_WORD = "BANNED_WORD_PRESENT"
# One batch call must fit every selected draft in a single response, so its
# output cap has a floor well above the single-draft default.
BATCH_MIN_MAX_TOKENS = 4096


class BatchDrafts(BaseModel):
    """Structured-output schema: one optional post text per platform."""

    x: str | None = None
    linkedin: str | None = None
    instagram: str | None = None


@dataclass
class BatchResult:
    """Outcome of one batch generation: drafts plus per-platform failures."""

    drafts: list[DraftInfo] = field(default_factory=list)
    errors: list[PlatformErrorInfo] = field(default_factory=list)
    failures: list[PostForgeError] = field(default_factory=list)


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


def _effective_banned_words(banned_words: list[str] | None) -> list[str]:
    """``None`` means the default banned list; an explicit ``[]`` disables it."""

    return list(DEFAULT_BANNED_WORDS) if banned_words is None else list(banned_words)


def find_banned_words(text: str, banned_words: list[str]) -> list[str]:
    """Return banned terms present in ``text`` (case/whitespace-insensitive)."""

    normalized_text = " ".join(text.lower().split())
    found: list[str] = []
    seen: set[str] = set()
    for term in banned_words:
        normalized_term = " ".join(term.lower().split())
        if normalized_term and normalized_term in normalized_text and normalized_term not in seen:
            seen.add(normalized_term)
            found.append(term)
    return found


def _prepare_text(platform: Platform, raw: Any, source_url: str | None) -> tuple[str, bool]:
    """Clean one raw post and append the source link if it fits."""

    text = clean_draft_text(raw)
    if not text:
        return "", False
    return append_source_url(platform, text, source_url)


def _build_draft_info(
    platform: Platform,
    text: str,
    url_included: bool,
    source_url: str | None,
    banned_words: list[str] | None = None,
) -> DraftInfo:
    """Count, flag over-limit text, and extract hashtags (from the text itself)."""

    info = PLATFORM_INFO[platform]
    warnings: list[str] = []
    over_limit = len(text) > info.max_chars
    if over_limit:
        warnings.append(WARNING_OVER_LIMIT)

    hashtag_source = remove_source_url(text, source_url) if url_included else text
    hashtags = extract_hashtags(hashtag_source)
    low, high = info.hashtags
    if not low <= len(hashtags) <= high:
        warnings.append(WARNING_HASHTAG_COUNT)

    if banned_words and find_banned_words(hashtag_source, banned_words):
        warnings.append(WARNING_BANNED_WORD)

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


def generate_draft(
    platform: Platform,
    article: str,
    *,
    title: str = "",
    source_url: str | None = None,
    previous_draft: str | None = None,
    tone: Tone | str = Tone.NEUTRAL,
    point_of_view: PointOfView | str = PointOfView.SUMMARY,
    your_take: str | None = None,
    voice_profile: VoiceProfile | dict[str, Any] | None = None,
    banned_words: list[str] | None = None,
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

    effective_banned = _effective_banned_words(banned_words)
    inputs = prompt_inputs(
        platform,
        article=article,
        title=title,
        source_url=source_url,
        previous_draft=previous_draft,
        tone=tone,
        point_of_view=point_of_view,
        your_take=your_take,
        voice_profile=voice_profile,
        banned_words=effective_banned,
    )
    text, url_included = _prepare_text(
        platform, invoke_chain(draft_chain, inputs), source_url
    )
    if not text:
        raise EmptyDraftError()

    if len(text) > info.max_chars or find_banned_words(text, effective_banned):
        if url_included:
            text = remove_source_url(text, source_url)
            url_included = False

        repaired = _repair_length(
            platform,
            text,
            repair_chain=repair_chain,
            settings=settings,
            tone=tone,
            point_of_view=point_of_view,
            your_take=your_take,
            voice_profile=voice_profile,
            banned_words=effective_banned,
        )
        if repaired:
            text = repaired

    return _build_draft_info(platform, text, url_included, source_url, effective_banned)


def parse_batch_drafts(raw: Any, platforms: list[Platform]) -> dict[Platform, str]:
    """Parse structured batch output into ``{platform: raw text}``.

    Accepts a ``BatchDrafts`` instance, a mapping, or a JSON string (possibly
    fenced). Raises ``EmptyDraftError`` when the output cannot be understood
    at all; platforms absent from a well-formed response are simply missing
    from the result so the caller can report them per platform.
    """

    data: Any = raw
    if isinstance(data, BaseModel):
        data = data.model_dump()
    if isinstance(data, str):
        text = strip_code_fences(data.strip())
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            start, end = text.find("{"), text.rfind("}")
            if start == -1 or end <= start:
                raise EmptyDraftError() from None
            try:
                data = json.loads(text[start : end + 1])
            except (json.JSONDecodeError, ValueError):
                raise EmptyDraftError() from None
    if not isinstance(data, dict):
        raise EmptyDraftError()

    parsed_urls = BatchDrafts.model_validate(data)
    result: dict[Platform, str] = {}
    for platform in platforms:
        value = getattr(parsed_urls, platform.value)
        if isinstance(value, str) and value.strip():
            result[platform] = value
    return result


def _structured_batch_chain(prompt: Any, *, model: Any, settings: Settings | None, temperature: float | None) -> Any:
    """Build ``prompt | structured model`` with a JSON-parser fallback.

    Production models get native JSON-schema structured output. Models that
    do not implement it (including test fakes) fall back to parsing the JSON
    text with the same ``BatchDrafts`` validation in ``parse_batch_drafts``.
    """

    if model is None:
        resolved = settings or get_settings()
        chat_model = build_chat_model(
            settings=resolved,
            temperature=temperature,
            max_tokens=max(resolved.llm_max_tokens, BATCH_MIN_MAX_TOKENS),
        )
    else:
        chat_model = model

    structured = None
    with_structured_output = getattr(chat_model, "with_structured_output", None)
    if with_structured_output is not None:
        try:
            structured = with_structured_output(BatchDrafts, method="json_schema")
        except Exception:  # noqa: BLE001 - fall back to JSON text parsing
            structured = None
    if structured is not None:
        return prompt | structured
    return prompt | chat_model | JsonOutputParser()


def build_batch_chain(
    platforms: list[Platform],
    *,
    model: Any | None = None,
    settings: Settings | None = None,
    temperature: float | None = None,
) -> Any:
    """Build the one-call chain that drafts every selected platform."""

    return _structured_batch_chain(
        build_batch_prompt(platforms), model=model, settings=settings, temperature=temperature
    )


def build_batch_repair_chain(
    *,
    model: Any | None = None,
    settings: Settings | None = None,
    temperature: float | None = 0.3,
) -> Any:
    """Build the one-call chain that shortens every over-limit draft together."""

    return _structured_batch_chain(
        build_batch_length_repair_prompt(), model=model, settings=settings, temperature=temperature
    )


def generate_drafts_batch(
    platforms: list[Platform],
    article: str,
    *,
    title: str = "",
    source_url: str | None = None,
    tone: Tone | str = Tone.NEUTRAL,
    point_of_view: PointOfView | str = PointOfView.SUMMARY,
    your_take: str | None = None,
    voice_profile: VoiceProfile | dict[str, Any] | None = None,
    banned_words: list[str] | None = None,
    chain: Any | None = None,
    repair_chain: Any | None = None,
    settings: Settings | None = None,
) -> BatchResult:
    """Generate all selected platforms in one structured call.

    Lengths are checked in code; any over-limit drafts are repaired together
    in a single second call. A platform missing (or empty) in the response
    becomes a per-platform ``EMPTY_DRAFT`` error instead of failing the rest.
    ``chain``/``repair_chain`` are injected in tests (already-built runnables).
    """

    selected = list(platforms)
    effective_banned = _effective_banned_words(banned_words)
    main_chain = chain or build_batch_chain(selected, settings=settings)
    raw = invoke_chain(
        main_chain,
        batch_prompt_inputs(
            selected,
            article=article,
            title=title,
            source_url=source_url,
            tone=tone,
            point_of_view=point_of_view,
            your_take=your_take,
            voice_profile=voice_profile,
            banned_words=effective_banned,
        ),
    )
    parsed = parse_batch_drafts(raw, selected)

    result = BatchResult()
    entries: dict[Platform, tuple[str, bool]] = {}

    def record_error(platform: Platform, exc: PostForgeError) -> None:
        result.errors.append(
            PlatformErrorInfo(platform=platform, code=exc.code, message=exc.message)
        )
        result.failures.append(exc)

    for platform in selected:
        if platform not in parsed:
            record_error(platform, EmptyDraftError())
            continue
        text, url_included = _prepare_text(platform, parsed[platform], source_url)
        if not text:
            record_error(platform, EmptyDraftError())
            continue
        entries[platform] = (text, url_included)

    # One joint repair covers both over-limit drafts and banned-word hits.
    banned_found = {
        platform: find_banned_words(entries[platform][0], effective_banned)
        for platform in selected
        if platform in entries
    }
    over_limit = [
        platform
        for platform in selected
        if platform in entries
        and (
            len(entries[platform][0]) > PLATFORM_INFO[platform].max_chars
            or banned_found[platform]
        )
    ]
    if over_limit:
        # A source link is dropped before repair (it can be re-added by the
        # caller later in spirit), matching the single-draft path.
        repair_inputs = []
        for platform in over_limit:
            text, url_included = entries[platform]
            if url_included:
                text = remove_source_url(text, source_url)
                entries[platform] = (text, False)
            info = PLATFORM_INFO[platform]
            repair_inputs.append(
                {
                    "platform": platform.value,
                    "label": PLATFORM_LABELS[platform],
                    "limit": info.max_chars,
                    "target": info.target_chars[1],
                    "over_by": len(text) - info.max_chars,
                    "banned_words": banned_found[platform],
                    "draft": text,
                }
            )

        repair = repair_chain or build_batch_repair_chain(settings=settings)
        try:
            repaired_raw = invoke_chain(
                repair,
                {
                    "platform_ids": ", ".join(p.value for p in over_limit),
                    "drafts_json": json.dumps(repair_inputs, ensure_ascii=False),
                    "style_block": style_block(
                        tone, point_of_view, your_take, voice_profile, effective_banned
                    ),
                },
            )
        except PostForgeError as exc:
            for platform in over_limit:
                entries.pop(platform, None)
                record_error(platform, exc)
        else:
            try:
                repaired = parse_batch_drafts(repaired_raw, over_limit)
            except EmptyDraftError:
                repaired = {}
            for platform in over_limit:
                if platform in repaired:
                    cleaned = clean_draft_text(repaired[platform])
                    if cleaned:
                        entries[platform] = (cleaned, False)

    result.drafts = [
        _build_draft_info(platform, *entries[platform], source_url, effective_banned)
        for platform in selected
        if platform in entries
    ]
    return result


def _repair_length(
    platform: Platform,
    text: str,
    *,
    repair_chain: Any | None,
    settings: Settings | None,
    tone: Tone | str = Tone.NEUTRAL,
    point_of_view: PointOfView | str = PointOfView.SUMMARY,
    your_take: str | None = None,
    voice_profile: VoiceProfile | dict[str, Any] | None = None,
    banned_words: list[str] | None = None,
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
            "style_block": style_block(
                tone, point_of_view, your_take, voice_profile, banned_words
            ),
        },
    )
    return clean_draft_text(result)
