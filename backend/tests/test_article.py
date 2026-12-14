"""Tests for article normalization and the length policy."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from app.services.article import (
    CONDENSE_THRESHOLD,
    TRUNCATED_WARNING,
    prepare_article,
)
from app.services.errors import ArticleTooLongError, ArticleTooShortError
from app.utils.text import normalize_whitespace


def _article_text(length: int) -> str:
    text = ("article words " * ((length // 14) + 2))[:length]
    if text.endswith(" "):
        text = text[:-1] + "x"
    return text


def test_short_article_under_8000_chars_is_untouched() -> None:
    text = _article_text(7_000)

    document = prepare_article(text)

    assert document.text == text
    assert document.char_count == 7_000
    assert document.original_char_count == 7_000
    assert document.condensed is False
    assert document.warnings == ()


def test_long_article_triggers_condense_function() -> None:
    text = _article_text(20_000)
    condensed_text = "A short factual summary. " * 20
    condense = Mock(return_value=condensed_text)

    document = prepare_article(
        text,
        title="  A   Long Article ",
        source_url="https://example.com/long",
        condense=condense,
    )

    condense.assert_called_once_with(normalize_whitespace(text))
    assert document.text == normalize_whitespace(condensed_text)
    assert document.original_char_count == 20_000
    assert document.char_count == len(normalize_whitespace(condensed_text))
    assert document.condensed is True
    assert document.title == "A Long Article"
    assert document.source_url == "https://example.com/long"


def test_article_over_100000_chars_returns_413() -> None:
    condense = Mock(return_value="not used")

    with pytest.raises(ArticleTooLongError) as raised:
        prepare_article(_article_text(120_000), condense=condense)

    assert raised.value.code == "ARTICLE_TOO_LONG"
    assert raised.value.status_code == 413
    condense.assert_not_called()


def test_whitespace_is_collapsed() -> None:
    text = "  Small \n\n teams\t ship   faster.  " + " More   words." * 30

    document = prepare_article(text)

    assert document.text.startswith("Small teams ship faster.")
    assert "  " not in document.text
    assert "\n" not in document.text
    assert "\t" not in document.text


def test_article_under_200_chars_is_rejected() -> None:
    with pytest.raises(ArticleTooShortError) as raised:
        prepare_article("a" * 199)

    assert raised.value.code == "ARTICLE_TOO_SHORT"
    assert raised.value.status_code == 422


def test_article_at_minimum_length_is_accepted() -> None:
    document = prepare_article("a" * 200)

    assert document.char_count == 200


def test_condensed_output_over_threshold_is_truncated_at_a_word_boundary() -> None:
    text = _article_text(1_500)
    condense = Mock(return_value="note " * 300)

    document = prepare_article(text, condense=condense, condense_threshold=1_000)

    assert document.condensed is True
    assert len(document.text) <= 1_000
    assert not document.text.endswith(" ")
    assert TRUNCATED_WARNING in document.warnings
    assert CONDENSE_THRESHOLD == 8_000
