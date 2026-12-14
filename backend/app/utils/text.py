"""Shared text helpers used by scraping, article preparation, and generation."""

from __future__ import annotations

import re

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_whitespace(text: str) -> str:
    """Collapse every run of whitespace to one space and trim the ends."""

    return _WHITESPACE_RE.sub(" ", text).strip()
