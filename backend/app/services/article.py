"""Normalize article text and enforce the article length policy."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import Settings
from app.prompts.condense_prompt import build_condense_prompt, build_reduce_prompt
from app.services.errors import ArticleTooLongError, ArticleTooShortError, PostForgeError
from app.services.llm import build_chain, invoke_chain, translate_llm_error
from app.utils.text import normalize_whitespace

MIN_ARTICLE_CHARS = 200
CONDENSE_THRESHOLD = 8_000
MAX_ARTICLE_CHARS = 100_000
CHUNK_SIZE = 4_000
CHUNK_OVERLAP = 300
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


def condense_article(
    text: str,
    *,
    chain: Any | None = None,
    reduce_chain: Any | None = None,
    settings: Settings | None = None,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> str:
    """Summarize long text in chunks, then merge the notes once if needed."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    chunks = [chunk for chunk in splitter.split_text(text) if chunk.strip()]
    if not chunks:
        return ""

    map_chain = chain or build_chain(
        build_condense_prompt(),
        settings=settings,
        temperature=0.2,
    )
    try:
        notes = map_chain.batch(
            [{"chunk": chunk} for chunk in chunks],
            config={"max_concurrency": 2},
        )
    except PostForgeError:
        raise
    except Exception as exc:  # noqa: BLE001 - mapped below or re-raised untouched
        mapped = translate_llm_error(exc)
        if mapped is None:
            raise
        raise mapped from exc

    merged = "\n\n".join(str(note).strip() for note in notes if str(note).strip())
    if len(merged) > CONDENSE_THRESHOLD:
        merger = reduce_chain or build_chain(
            build_reduce_prompt(),
            settings=settings,
            temperature=0.2,
        )
        merged = str(invoke_chain(merger, {"notes": merged})).strip()
    return merged
