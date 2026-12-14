"""A requests session that follows redirects safely and caps response sizes."""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

import requests

from app.services.errors import (
    PageTooLargeError,
    ScrapeFailedError,
    ScrapeTimeoutError,
    TooManyRedirectsError,
    UnsupportedContentError,
    URLNotAllowedError,
)
from app.services.url_guard import validate_public_url

ALLOWED_CONTENT_TYPES = frozenset({"text/html", "application/xhtml+xml", "text/plain"})
DEFAULT_MAX_REDIRECTS = 3
DEFAULT_MAX_BYTES = 2_000_000
DEFAULT_TIMEOUT_SECONDS = 10.0
USER_AGENT = "PostForge/0.1 (+https://your-domain.example)"
_CHUNK_SIZE = 16 * 1024


class SafeSession(requests.Session):
    """Fetch a single public page with manual, re-validated redirects.

    Every hop is checked with :func:`validate_public_url` before the request is
    sent, environment proxies are ignored, TLS verification is forced on, and
    the body is streamed until the byte cap is reached.
    """

    def __init__(
        self,
        *,
        max_redirects: int = DEFAULT_MAX_REDIRECTS,
        max_bytes: int = DEFAULT_MAX_BYTES,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        super().__init__()
        if max_redirects < 0:
            raise ValueError("max_redirects cannot be negative.")
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")

        self.max_redirects = max_redirects
        self.max_bytes = max_bytes
        self.timeout_seconds = float(timeout_seconds)
        self.trust_env = False
        self.verify = True
        self.proxies = {}
        self.headers["User-Agent"] = USER_AGENT

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """Route GET through the guarded fetch; other methods are not needed."""

        if method.upper() != "GET":
            raise ValueError("SafeSession only supports GET requests.")
        return self._safe_get(url, **kwargs)

    def _safe_get(self, url: str, **kwargs: Any) -> requests.Response:
        request_kwargs = dict(kwargs)
        request_kwargs.pop("allow_redirects", None)
        request_kwargs.pop("stream", None)
        request_kwargs.pop("proxies", None)
        request_kwargs["allow_redirects"] = False
        request_kwargs["stream"] = True
        request_kwargs["verify"] = True
        timeout = self._clamp_timeout(request_kwargs.pop("timeout", None))

        current_url = validate_public_url(url)
        history: list[requests.Response] = []
        redirects_followed = 0

        while True:
            try:
                response = super().request(
                    "GET",
                    current_url,
                    timeout=timeout,
                    **request_kwargs,
                )
            except requests.Timeout as exc:
                raise ScrapeTimeoutError() from exc
            except requests.RequestException as exc:
                raise ScrapeFailedError() from exc

            if response.is_redirect:
                location = response.headers.get("Location", "")
                history.append(response)
                response.close()
                redirects_followed += 1
                if redirects_followed > self.max_redirects:
                    raise TooManyRedirectsError()

                try:
                    next_url = urljoin(current_url, location)
                except ValueError as exc:
                    raise URLNotAllowedError("That URL redirected to a malformed address.") from exc
                current_url = validate_public_url(next_url)
                continue

            if response.status_code < 400:
                media_type = (
                    response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                )
                if media_type not in ALLOWED_CONTENT_TYPES:
                    response.close()
                    raise UnsupportedContentError()

            declared_length = response.headers.get("Content-Length")
            if declared_length:
                try:
                    too_large = int(declared_length) > self.max_bytes
                except ValueError:
                    too_large = False
                if too_large:
                    response.close()
                    raise PageTooLargeError()

            chunks: list[bytes] = []
            total = 0
            try:
                for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > self.max_bytes:
                        raise PageTooLargeError()
                    chunks.append(chunk)
            except requests.Timeout as exc:
                raise ScrapeTimeoutError() from exc
            except requests.RequestException as exc:
                raise ScrapeFailedError() from exc
            finally:
                response.close()

            response._content = b"".join(chunks)
            response._content_consumed = True
            response.history = history
            return response

    def _clamp_timeout(self, value: Any) -> float | tuple[float, ...]:
        """Never let a caller exceed the session's timeout budget."""

        if value is None:
            return self.timeout_seconds
        if isinstance(value, (tuple, list)):
            parts = list(value)[:2]
            return tuple(
                max(0.1, min(float(part), self.timeout_seconds)) for part in parts
            )
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return self.timeout_seconds
        if numeric <= 0:
            return self.timeout_seconds
        return min(numeric, self.timeout_seconds)
