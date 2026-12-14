"""Normalize article text and enforce the article length policy."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from app.services.errors import ArticleTooLongError, ArticleTooShortError
from app.utils.text import normalize_whitespace

MIN_ARTICLE_CHARS = 200
CONDENSE_THRESHOLD = 8_000
MAX_ARTICLE_CHARS = 100_000
TRUNCATED_WARNING = "ARTICLE_TRUNCATED"


@dataclass(frozen=True, slots=True)
class Document:
    """A normalized article plus the metadata needed for generation and the API."""

    text: str
    title: str = ""
    source_url: str | None = None
    original_char_count: int = 0
    condensed: bool = False
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def char_count(self) -> int:
        return len(self.text)


def prepare_article(
    text: str,
    *,
    title: str = "",
    source_url: str | None = None,
    condense: Callable[[str], str] | None = None,
    min_chars: int = MIN_ARTICLE_CHARS,
    condense_threshold: int = CONDENSE_THRESHOLD,
    max_chars: int = MAX_ARTICLE_CHARS,
) -> Document:
    """Normalize text, reject extremes, and condense anything over the threshold."""

    normalized = normalize_whitespace(text)
    original_char_count = len(normalized)

    if original_char_count < min_chars:
        raise ArticleTooShortError()
    if original_char_count > max_chars:
        raise ArticleTooLongError()

    final_text = normalized
    condensed = False
    warnings: list[str] = []

    if original_char_count > condense_threshold:
        if condense is None:
            raise ValueError("A condense function is required for long articles.")
        final_text = normalize_whitespace(condense(normalized))
        condensed = True

        if len(final_text) < min_chars:
            raise ArticleTooShortError("The condensed article was too short.")
        if len(final_text) > condense_threshold:
            final_text = _truncate_at_word_boundary(final_text, condense_threshold)
            warnings.append(TRUNCATED_WARNING)

    return Document(
        text=final_text,
        title=normalize_whitespace(title),
        source_url=source_url,
        original_char_count=original_char_count,
        condensed=condensed,
        warnings=tuple(warnings),
    )


def _truncate_at_word_boundary(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text

    clipped = text[:limit]
    boundary = clipped.rfind(" ")
    if boundary > 0:
        clipped = clipped[:boundary]
    return clipped.rstrip()
