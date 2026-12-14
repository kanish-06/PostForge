"""Domain errors that map cleanly to the public API error envelope."""

from __future__ import annotations

from typing import Any


class PostForgeError(Exception):
    """Base class for expected failures with a stable public error code."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    default_message: str = "Something went wrong. Please try again."
    default_details: dict[str, Any] | None = None

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        if details is None and self.default_details is not None:
            details = dict(self.default_details)
        self.details = details
        super().__init__(self.message)


class URLNotAllowedError(PostForgeError):
    status_code = 422
    code = "URL_NOT_ALLOWED"
    default_message = (
        "That URL is not allowed. Enter a public http:// or https:// article URL."
    )


class URLUnreachableError(PostForgeError):
    status_code = 422
    code = "URL_UNREACHABLE"
    default_message = (
        "That domain could not be found. Check the URL or paste the article text."
    )


class TooManyRedirectsError(PostForgeError):
    status_code = 422
    code = "TOO_MANY_REDIRECTS"
    default_message = "That URL redirected too many times."


class PageTooLargeError(PostForgeError):
    status_code = 413
    code = "PAGE_TOO_LARGE"
    default_message = (
        "That page is too large to process. Paste the relevant excerpt instead."
    )


class UnsupportedContentError(PostForgeError):
    status_code = 422
    code = "UNSUPPORTED_CONTENT"
    default_message = "Only HTML or plain text pages are supported. Paste the article text instead."


class ScrapeTimeoutError(PostForgeError):
    status_code = 504
    code = "SCRAPE_TIMEOUT"
    default_message = (
        "That page took too long to respond. Paste the article text and try again."
    )


class ScrapeFailedError(PostForgeError):
    status_code = 502
    code = "SCRAPE_FAILED"
    default_message = "That page could not be fetched. Paste the article text and try again."


class ScrapeBlockedError(PostForgeError):
    status_code = 422
    code = "SCRAPE_BLOCKED"
    default_message = (
        "That page blocked automated access. Paste the article text and try again."
    )
    default_details = {"fallback": "paste_text"}


class ScrapeEmptyError(PostForgeError):
    status_code = 422
    code = "SCRAPE_EMPTY"
    default_message = (
        "That page did not contain enough readable text. Paste the article text instead."
    )
    default_details = {"fallback": "paste_text"}


class ScrapeNotFoundError(PostForgeError):
    status_code = 422
    code = "SCRAPE_NOT_FOUND"
    default_message = "That page was not found. Check the URL and try again."
    default_details = {"fallback": "paste_text"}


class ArticleTooLongError(PostForgeError):
    status_code = 413
    code = "ARTICLE_TOO_LONG"
    default_message = (
        "That article is too long. Paste a shorter excerpt (up to 100,000 characters)."
    )


class ArticleTooShortError(PostForgeError):
    status_code = 422
    code = "ARTICLE_TOO_SHORT"
    default_message = "That article is too short. Paste at least 200 characters."


class LLMError(PostForgeError):
    """Base class for provider failures; messages never include provider payloads."""

    status_code = 502


class LLMAuthError(LLMError):
    code = "LLM_AUTH_ERROR"
    default_message = (
        "The AI provider rejected the server's credentials. "
        "Check the backend configuration and try again."
    )


class LLMModelNotFoundError(LLMError):
    code = "LLM_MODEL_NOT_FOUND"
    default_message = (
        "The configured AI model is not available from the provider. "
        "Check the backend configuration."
    )


class LLMUpstreamError(LLMError):
    code = "LLM_UPSTREAM_ERROR"
    default_message = "The AI provider returned an error. Try again in a moment."


class LLMRateLimitedError(LLMError):
    status_code = 429
    code = "LLM_RATE_LIMITED"
    default_message = "The AI provider is rate-limiting us. Try again in a moment."


class LLMTimeoutError(LLMError):
    status_code = 504
    code = "LLM_TIMEOUT"
    default_message = "The AI provider took too long to respond. Try again."


class GenerationRefusedError(PostForgeError):
    status_code = 422
    code = "GENERATION_REFUSED"
    default_message = (
        "The AI provider refused to generate this draft. Try a different excerpt."
    )


class EmptyDraftError(PostForgeError):
    status_code = 502
    code = "EMPTY_DRAFT"
    default_message = "The AI provider returned an empty draft. Try again."


class RateLimitedError(PostForgeError):
    status_code = 429
    code = "RATE_LIMITED"
    default_message = "Too many requests. Please wait a moment and try again."


class BusyError(PostForgeError):
    status_code = 503
    code = "BUSY"
    default_message = "The server is busy right now. Please try again in a moment."
