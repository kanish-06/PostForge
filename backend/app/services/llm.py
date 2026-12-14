"""Build the chat model and LCEL chains for any OpenAI-compatible endpoint.

The provider, model, key, and limits come only from :class:`app.config.Settings`.
No value is hardcoded here, and domain errors never repeat the provider payload.
"""

from __future__ import annotations

from typing import Any

import openai
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI

from app.config import Settings, get_settings
from app.services.errors import (
    GenerationRefusedError,
    LLMAuthError,
    LLMModelNotFoundError,
    LLMRateLimitedError,
    LLMTimeoutError,
    LLMUpstreamError,
    PostForgeError,
)

SMOKE_MESSAGES = (
    (
        "system",
        "You are a connectivity check for a social media drafting app. "
        "Follow the instruction exactly.",
    ),
    ("human", "Reply with one short greeting for PostForge in at most ten words."),
)


def build_chat_model(
    *,
    settings: Settings | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> ChatOpenAI:
    """Create the chat model from settings, preserving the secret wrapper."""

    resolved = settings or get_settings()
    if resolved.llm_api_key is None:
        raise RuntimeError("LLM_API_KEY is not configured.")

    return ChatOpenAI(
        base_url=resolved.llm_base_url,
        api_key=resolved.llm_api_key.get_secret_value(),
        model=resolved.llm_model,
        temperature=resolved.llm_temperature if temperature is None else temperature,
        max_tokens=resolved.llm_max_tokens if max_tokens is None else max_tokens,
        timeout=resolved.llm_timeout_seconds,
        max_retries=resolved.llm_max_retries,
        use_responses_api=False,
    )


def build_chain(
    prompt: ChatPromptTemplate,
    *,
    model: Any | None = None,
    settings: Settings | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> Runnable:
    """Return ``prompt | model | StrOutputParser()`` with an injectable model."""

    chat_model = model or build_chat_model(
        settings=settings,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return prompt | chat_model | StrOutputParser()


def build_smoke_chain(
    *,
    model: Any | None = None,
    settings: Settings | None = None,
) -> Runnable:
    """A tiny chain used only by the manual smoke script and integration test."""

    prompt = ChatPromptTemplate.from_messages(SMOKE_MESSAGES)
    return build_chain(prompt, model=model, settings=settings)


def run_smoke(
    *,
    chain: Any | None = None,
    model: Any | None = None,
    settings: Settings | None = None,
) -> str:
    """Invoke the smoke chain once and return its text."""

    smoke_chain = chain or build_smoke_chain(model=model, settings=settings)
    result = invoke_chain(smoke_chain, {})
    return str(result).strip()


def invoke_chain(chain: Any, inputs: dict[str, Any]) -> Any:
    """Invoke a chain, converting known provider failures into domain errors."""

    try:
        return chain.invoke(inputs)
    except PostForgeError:
        raise
    except Exception as exc:  # noqa: BLE001 - mapped below or re-raised untouched
        mapped = translate_llm_error(exc)
        if mapped is None:
            raise
        raise mapped from exc


def translate_llm_error(exc: BaseException) -> PostForgeError | None:
    """Map OpenAI-compatible SDK failures to stable public error codes.

    Returns ``None`` for exceptions that are not provider/network failures so
    programming errors are not hidden behind a generic upstream message.
    """

    if isinstance(exc, PostForgeError):
        return exc
    if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return LLMAuthError()
    if isinstance(exc, (openai.APITimeoutError, TimeoutError)):
        return LLMTimeoutError()
    if isinstance(exc, openai.RateLimitError):
        return LLMRateLimitedError()
    if isinstance(exc, openai.BadRequestError):
        return GenerationRefusedError()
    if isinstance(exc, openai.NotFoundError):
        if "model" in str(exc).lower():
            return LLMModelNotFoundError()
        return LLMUpstreamError()
    if isinstance(exc, (openai.APIConnectionError, openai.InternalServerError)):
        return LLMUpstreamError()

    status = getattr(exc, "status_code", None)
    if not isinstance(status, int):
        return None
    if status in {401, 403}:
        return LLMAuthError()
    if status == 404:
        return LLMModelNotFoundError() if "model" in str(exc).lower() else LLMUpstreamError()
    if status in {408, 504}:
        return LLMTimeoutError()
    if status == 429:
        return LLMRateLimitedError()
    if status in {400, 422}:
        return GenerationRefusedError()
    if status >= 500:
        return LLMUpstreamError()
    return None


__all__ = [
    "build_chain",
    "build_chat_model",
    "build_smoke_chain",
    "invoke_chain",
    "run_smoke",
    "translate_llm_error",
]
