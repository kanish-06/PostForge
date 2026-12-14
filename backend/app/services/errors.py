"""Domain errors that map cleanly to the public API error envelope."""

from __future__ import annotations

from typing import Any


class PostForgeError(Exception):
    """Base class for expected failures with a stable public error code."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    default_message: str = "Something went wrong. Please try again."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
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
