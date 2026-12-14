"""Shared pytest fixtures."""

from __future__ import annotations

import os

import pytest

# Set a placeholder before importing the app so config validation succeeds.
os.environ.setdefault("LLM_API_KEY", "test-placeholder-key")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services.rate_limit import llm_limiter, rate_limiter  # noqa: E402


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """Each test starts with a fresh per-IP window and LLM semaphore set."""
    rate_limiter.reset()
    llm_limiter.reset()
    yield
    rate_limiter.reset()
    llm_limiter.reset()


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client
