"""Shared text helpers used by scraping, article preparation, and generation."""

from __future__ import annotations

import html
import re

_WHITESPACE_RE = re.compile(r"\s+")
_INLINE_SPACE_RE = re.compile(r"[ \t\f\v]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")
_FENCE_START_RE = re.compile(r"^```[^\n]*\n?")
_LABEL_RE = re.compile(
    r"^\s*(?:here(?:'s| is)(?: the| your)? )?"
    r"(?:post|draft|tweet|caption|linkedin post|instagram caption|x post)"
    r"(?: for [A-Za-z]+)?\s*[:\-–—]\s*",
    re.IGNORECASE,
)
_HTML_TAG_RE = re.compile(r"</?[A-Za-z][^>]*>")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)


def normalize_whitespace(text: str) -> str:
    """Collapse every run of whitespace to one space and trim the ends."""

    return _WHITESPACE_RE.sub(" ", text).strip()


def normalize_draft_whitespace(text: str) -> str:
    """Tidy a draft while preserving intentional line breaks."""

    unified = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [_INLINE_SPACE_RE.sub(" ", line).strip() for line in unified.split("\n")]
    collapsed = _BLANK_LINES_RE.sub("\n\n", "\n".join(lines))
    return collapsed.strip()


def strip_code_fences(text: str) -> str:
    """Remove a leading ``` fence and its optional closing fence."""

    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = _FENCE_START_RE.sub("", cleaned, count=1).strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].rstrip()
    return cleaned


def strip_leading_label(text: str) -> str:
    """Drop labels such as ``Post:`` or ``Here is your draft:``."""

    cleaned = _LABEL_RE.sub("", text, count=1)
    return cleaned.strip()


def strip_html(text: str) -> str:
    """Escape-decode and remove HTML tags the model may have emitted."""

    return _HTML_TAG_RE.sub("", html.unescape(text))


def strip_urls(text: str) -> str:
    """Remove every URL from model output; the app appends the source link."""

    return _URL_RE.sub("", text)


def extract_hashtags(text: str) -> list[str]:
    """Extract unique hashtags, deduplicated case-insensitively in output order."""

    seen: set[str] = set()
    hashtags: list[str] = []
    for tag in _HASHTAG_RE.findall(text):
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        hashtags.append(tag)
    return hashtags
