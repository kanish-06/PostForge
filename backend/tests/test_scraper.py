"""Scraper tests against a loopback HTTP server. No external network is used."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.services.errors import (
    ScrapeBlockedError,
    ScrapeEmptyError,
    URLNotAllowedError,
)
from app.services.scraper import scrape_url
from app.services.url_guard import validate_public_url

ARTICLE_HTML = """<!doctype html>
<html>
  <head>
    <title>  A Clean   Test Article </title>
    <meta property="og:title" content="OG fallback title">
  </head>
  <body>
    <header>Site header</header>
    <nav>Menu</nav>
    <main>
      <article>
        <h1>Heading inside the article</h1>
        <p>Hello   world. This   paragraph has enough words to survive extraction.</p>
        <script>alert("never include this")</script>
        <p>Small teams ship faster because every decision has one owner. Clear ownership removes waiting, meetings, and handoffs.</p>
        <p>When a team grows, communication paths multiply. Keeping the group small keeps the feedback loop short and the product focused.</p>
        <aside>Related links</aside>
      </article>
    </main>
    <footer>Footer text</footer>
  </body>
</html>
"""


class _Handler(BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_GET(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        type(self).hits.append(self.path)
        if self.path == "/article":
            self._send(200, ARTICLE_HTML)
        elif self.path == "/blocked":
            self._send(403, "<html><body>Forbidden</body></html>")
        elif self.path == "/empty":
            self._send(200, "<html><head><title>Empty</title></head><body>  \n </body></html>")
        elif self.path == "/redirect-private":
            target = f"http://127.0.0.1:{self.server.server_port}/private-target"
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()
        elif self.path == "/private-target":
            self._send(200, ARTICLE_HTML)
        else:
            self._send(404, "<html><body>Not found</body></html>")

    def _send(self, status: int, body: str) -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return None


@pytest.fixture
def local_server() -> Iterator[tuple[str, list[str]]]:
    _Handler.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    try:
        yield base_url, _Handler.hits
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _allow_only(monkeypatch: pytest.MonkeyPatch, allowed_url: str) -> None:
    """Allow the local fixture URL while leaving the real guard in place elsewhere."""

    def validator(url: str) -> str:
        if url == allowed_url:
            return url
        return validate_public_url(url)

    monkeypatch.setattr("app.services.safe_session.validate_public_url", validator)


def test_scraper_extracts_title_and_clean_text(
    local_server: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    base_url, _ = local_server
    article_url = f"{base_url}/article"
    _allow_only(monkeypatch, article_url)

    page = scrape_url(article_url)

    assert page.title == "A Clean Test Article"
    assert page.text.startswith("Heading inside the article")
    assert "Hello world." in page.text
    assert "Small teams ship faster" in page.text
    assert "Site header" not in page.text
    assert "Menu" not in page.text
    assert "Footer text" not in page.text
    assert "Related links" not in page.text
    assert "never include this" not in page.text
    assert "  " not in page.text


def test_403_returns_scrape_blocked(
    local_server: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    base_url, _ = local_server
    blocked_url = f"{base_url}/blocked"
    _allow_only(monkeypatch, blocked_url)

    with pytest.raises(ScrapeBlockedError) as raised:
        scrape_url(blocked_url)

    assert raised.value.code == "SCRAPE_BLOCKED"
    assert raised.value.status_code == 422
    assert raised.value.details == {"fallback": "paste_text"}


def test_empty_page_returns_scrape_empty(
    local_server: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    base_url, _ = local_server
    empty_url = f"{base_url}/empty"
    _allow_only(monkeypatch, empty_url)

    with pytest.raises(ScrapeEmptyError) as raised:
        scrape_url(empty_url)

    assert raised.value.code == "SCRAPE_EMPTY"
    assert raised.value.status_code == 422
    assert raised.value.details == {"fallback": "paste_text"}


def test_private_address_is_blocked_through_the_scraper(
    local_server: tuple[str, list[str]],
) -> None:
    base_url, hits = local_server

    with pytest.raises(URLNotAllowedError):
        scrape_url(f"{base_url}/article")

    assert hits == []


def test_redirect_to_private_is_blocked_through_the_scraper(
    local_server: tuple[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    base_url, hits = local_server
    start_url = f"{base_url}/redirect-private"
    _allow_only(monkeypatch, start_url)

    with pytest.raises(URLNotAllowedError):
        scrape_url(start_url)

    # The first hop is allowed for the fixture, but the redirect target is not.
    assert hits == ["/redirect-private"]
