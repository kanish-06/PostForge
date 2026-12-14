"""Integration checks that need a real OpenAI-compatible endpoint.

Run explicitly with ``pytest -m integration`` after adding a real key to
``backend/.env``. The default ``pytest -q`` run excludes this module.
"""

from __future__ import annotations

import logging
import os

import pytest

from app.config import get_settings
from app.services.llm import build_chat_model, run_smoke

pytestmark = pytest.mark.integration

PLACEHOLDER_KEY = "test-placeholder-key"


def test_smoke_chain_returns_short_text_without_leaking_key(caplog: pytest.LogCaptureFixture) -> None:
    original = os.environ.get("LLM_API_KEY")
    if original == PLACEHOLDER_KEY:
        os.environ.pop("LLM_API_KEY", None)
    get_settings.cache_clear()
    try:
        try:
            settings = get_settings()
        except RuntimeError:
            pytest.skip("Add a real LLM_API_KEY to backend/.env to run integration tests.")
        if not settings.llm_configured:
            pytest.skip("Add a real LLM_API_KEY to backend/.env to run integration tests.")

        caplog.set_level(logging.DEBUG)
        text = run_smoke(model=build_chat_model(settings=settings))
    finally:
        if original is None:
            os.environ.pop("LLM_API_KEY", None)
        else:
            os.environ["LLM_API_KEY"] = original
        get_settings.cache_clear()

    assert text.strip()
    assert len(text) <= 500
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() not in caplog.text
