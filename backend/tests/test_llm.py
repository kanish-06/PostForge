"""Unit tests for the LLM factory, chain wiring, and provider error mapping."""

from __future__ import annotations

import httpx
import openai
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.prompts import ChatPromptTemplate

from app.config import Settings
from app.services.errors import LLMAuthError, LLMRateLimitedError, LLMTimeoutError
from app.services.llm import (
    build_chain,
    build_chat_model,
    invoke_chain,
    run_smoke,
    translate_llm_error,
)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "llm_base_url": "https://provider.invalid/v1",
        "llm_api_key": "fake-key-for-tests",
        "llm_model": "fake-model",
        "llm_temperature": 0.7,
        "llm_max_tokens": 200,
        "llm_timeout_seconds": 5,
        "llm_max_retries": 0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def provider_error(error_type: type[Exception], status: int) -> Exception:
    request = httpx.Request("POST", "https://provider.invalid/v1/chat/completions")
    response = httpx.Response(status, request=request)
    if error_type is openai.APITimeoutError:
        return error_type(request=request)
    return error_type("provider failure", response=response, body=None)


def test_build_chat_model_uses_configured_provider_and_hides_key() -> None:
    model = build_chat_model(settings=make_settings(), temperature=0.2)

    assert model.model_name == "fake-model"
    assert model.openai_api_base == "https://provider.invalid/v1"
    assert model.temperature == 0.2
    assert model.max_tokens == 200
    assert model.use_responses_api is False
    assert "fake-key-for-tests" not in repr(model)


def test_build_chain_returns_plain_text() -> None:
    prompt = ChatPromptTemplate.from_messages([("human", "Say {word}")])
    chain = build_chain(prompt, model=FakeListChatModel(responses=["hello"]))

    assert chain.invoke({"word": "hi"}) == "hello"


def test_run_smoke_uses_injected_chain() -> None:
    class StaticChain:
        def invoke(self, inputs: dict[str, object]) -> str:
            assert inputs == {}
            return "  PostForge is ready.  "

    assert run_smoke(chain=StaticChain()) == "PostForge is ready."


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (provider_error(openai.AuthenticationError, 401), LLMAuthError),
        (provider_error(openai.PermissionDeniedError, 403), LLMAuthError),
        (provider_error(openai.RateLimitError, 429), LLMRateLimitedError),
        (provider_error(openai.APITimeoutError, 504), LLMTimeoutError),
    ],
)
def test_translate_llm_error_maps_provider_failures(
    error: Exception, expected: type[Exception]
) -> None:
    mapped = translate_llm_error(error)

    assert isinstance(mapped, expected)


def test_invoke_chain_raises_domain_error_not_provider_payload() -> None:
    class RaisingChain:
        def invoke(self, inputs: dict[str, object]) -> str:
            raise provider_error(openai.AuthenticationError, 401)

    with pytest.raises(LLMAuthError) as caught:
        invoke_chain(RaisingChain(), {})

    assert "fake-key-for-tests" not in caught.value.message
    assert "provider failure" not in caught.value.message


def test_unknown_exception_is_not_masked() -> None:
    class BrokenChain:
        def invoke(self, inputs: dict[str, object]) -> str:
            raise ValueError("a programming error")

    with pytest.raises(ValueError, match="a programming error"):
        invoke_chain(BrokenChain(), {})
