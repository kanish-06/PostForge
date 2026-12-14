"""Fetch a public article with WebBaseLoader and extract its main text."""

from __future__ import annotations

from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup, Tag
from langchain_community.document_loaders import WebBaseLoader

from app.services.errors import (
    ScrapeBlockedError,
    ScrapeEmptyError,
    ScrapeFailedError,
    ScrapeNotFoundError,
)
from app.services.safe_session import DEFAULT_MAX_BYTES, DEFAULT_TIMEOUT_SECONDS, SafeSession
from app.utils.text import normalize_whitespace

MIN_SCRAPED_CHARS = 200
_REMOVED_TAGS = (
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "noscript",
    "svg",
    "iframe",
    "template",
)


@dataclass(frozen=True, slots=True)
class ScrapedPage:
    """The title and readable text extracted from a public page."""

    url: str
    title: str
    text: str


def scrape_url(
    url: str,
    *,
    session: SafeSession | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> ScrapedPage:
    """Scrape one URL, letting ``SafeSession`` guard every request and redirect."""

    safe_session = session or SafeSession(
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes,
    )
    loader = WebBaseLoader(
        web_paths=(url,),
        session=safe_session,
        raise_for_status=True,
        requests_kwargs={"timeout": timeout_seconds},
        show_progress=False,
    )

    try:
        soup = loader.scrape()
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        raise _http_error(status) from exc
    except requests.RequestException as exc:
        raise ScrapeFailedError() from exc

    title = _extract_title(soup)
    text = _extract_main_text(soup)
    if len(text) < MIN_SCRAPED_CHARS:
        raise ScrapeEmptyError()

    return ScrapedPage(url=url, title=title, text=text)


def _http_error(status: int | None) -> Exception:
    if status in {401, 403, 429}:
        return ScrapeBlockedError()
    if status in {404, 410}:
        return ScrapeNotFoundError()
    return ScrapeFailedError()


def _extract_title(soup: BeautifulSoup) -> str:
    title_tag = soup.find("title")
    if isinstance(title_tag, Tag):
        title = normalize_whitespace(title_tag.get_text(" "))
        if title:
            return title

    meta = soup.find("meta", attrs={"property": "og:title"})
    if not isinstance(meta, Tag):
        meta = soup.find("meta", attrs={"name": "og:title"})
    if isinstance(meta, Tag):
        return normalize_whitespace(str(meta.get("content", "")))

    return ""


def _extract_main_text(soup: BeautifulSoup) -> str:
    root: Tag | None = None
    for selector in ("article", "main"):
        candidate = soup.find(selector)
        if isinstance(candidate, Tag):
            root = candidate
            break

    if root is None:
        candidate = soup.find(attrs={"role": "main"})
        if isinstance(candidate, Tag):
            root = candidate

    if root is None:
        root = soup.body if isinstance(soup.body, Tag) else soup

    for tag in root.find_all(_REMOVED_TAGS):
        tag.decompose()

    return normalize_whitespace(root.get_text(" "))
