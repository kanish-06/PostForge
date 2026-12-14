"""Tests for SafeSession redirect, size, timeout, and content-type handling."""

from __future__ import annotations

import socket

import pytest
import requests
import responses

from app.services.errors import (
    PageTooLargeError,
    ScrapeTimeoutError,
    TooManyRedirectsError,
    UnsupportedContentError,
    URLNotAllowedError,
)
from app.services.safe_session import SafeSession

PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never let validation touch the real resolver or network."""

    def resolver(host: str, port: int, *args: object, **kwargs: object) -> list[tuple]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port))]

    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", resolver)


def test_session_ignores_proxy_environment_and_verifies_tls() -> None:
    session = SafeSession()

    assert session.trust_env is False
    assert session.verify is True
    assert session.headers["User-Agent"].startswith("PostForge/")


@pytest.mark.parametrize(
    "location",
    [
        "http://127.0.0.1/secret",
        "http://[::1]/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://example.com:8080/secret",
        "file:///etc/passwd",
    ],
)
@responses.activate
def test_redirect_to_an_unsafe_target_is_blocked(location: str) -> None:
    responses.add(
        responses.GET,
        "https://example.com/start",
        status=302,
        headers={"Location": location},
    )

    with pytest.raises(URLNotAllowedError) as raised:
        # Even asking for automatic redirects must not bypass the guard.
        SafeSession().get("https://example.com/start", allow_redirects=True)

    assert raised.value.code == "URL_NOT_ALLOWED"
    assert len(responses.calls) == 1


@responses.activate
def test_three_redirects_are_allowed() -> None:
    responses.add(
        responses.GET,
        "https://example.com/r0",
        status=302,
        headers={"Location": "/r1"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r1",
        status=301,
        headers={"Location": "/r2"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r2",
        status=307,
        headers={"Location": "/r3"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r3",
        body="hello",
        content_type="text/html; charset=utf-8",
    )

    response = SafeSession().get("https://example.com/r0")

    assert response.status_code == 200
    assert response.text == "hello"
    assert len(response.history) == 3
    assert len(responses.calls) == 4


@responses.activate
def test_four_redirects_are_rejected() -> None:
    responses.add(
        responses.GET,
        "https://example.com/r0",
        status=302,
        headers={"Location": "/r1"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r1",
        status=302,
        headers={"Location": "/r2"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r2",
        status=302,
        headers={"Location": "/r3"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r3",
        status=302,
        headers={"Location": "/r4"},
    )
    responses.add(
        responses.GET,
        "https://example.com/r4",
        body="too late",
        content_type="text/html",
    )

    with pytest.raises(TooManyRedirectsError) as raised:
        SafeSession().get("https://example.com/r0")

    assert raised.value.code == "TOO_MANY_REDIRECTS"
    assert raised.value.status_code == 422
    assert len(responses.calls) == 4


@responses.activate
def test_redirect_hostname_resolving_to_private_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses.add(
        responses.GET,
        "https://example.com/start",
        status=302,
        headers={"Location": "https://private-target.example/secret"},
    )

    def resolver(host: str, port: int, *args: object, **kwargs: object) -> list[tuple]:
        address = "10.1.2.3" if host == "private-target.example" else PUBLIC_IP
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", resolver)

    with pytest.raises(URLNotAllowedError):
        SafeSession().get("https://example.com/start")

    # The redirect target must be rejected before any second request is made.
    assert len(responses.calls) == 1


@responses.activate
def test_redirect_loop_is_rejected() -> None:
    for _ in range(4):
        responses.add(
            responses.GET,
            "https://example.com/loop",
            status=302,
            headers={"Location": "/loop"},
        )

    with pytest.raises(TooManyRedirectsError):
        SafeSession().get("https://example.com/loop")

    assert len(responses.calls) == 4


@responses.activate
def test_oversized_body_is_rejected() -> None:
    responses.add(
        responses.GET,
        "https://example.com/large",
        body=b"a" * 3_000_000,
        content_type="text/html",
    )

    with pytest.raises(PageTooLargeError) as raised:
        SafeSession().get("https://example.com/large")

    assert raised.value.code == "PAGE_TOO_LARGE"
    assert raised.value.status_code == 413


def test_oversized_stream_without_content_length_is_rejected() -> None:
    class OversizeRaw:
        def stream(self, chunk_size: int, decode_content: bool = False):
            for _ in range(200):
                yield b"a" * chunk_size

        def close(self) -> None:
            return None

        def release_conn(self) -> None:
            return None

    class OversizeAdapter(requests.adapters.BaseAdapter):
        def send(self, request: requests.PreparedRequest, **kwargs: object) -> requests.Response:
            response = requests.Response()
            response.status_code = 200
            response.headers["Content-Type"] = "text/html"
            response.raw = OversizeRaw()
            response.url = request.url
            response.request = request
            response.connection = self
            return response

        def close(self) -> None:
            return None

    session = SafeSession(max_bytes=1_000)
    session.mount("https://", OversizeAdapter())

    with pytest.raises(PageTooLargeError):
        session.get("https://example.com/large")


@responses.activate
def test_pdf_content_type_is_rejected() -> None:
    responses.add(
        responses.GET,
        "https://example.com/paper",
        body=b"%PDF-1.7\n",
        content_type="application/pdf",
    )

    with pytest.raises(UnsupportedContentError) as raised:
        SafeSession().get("https://example.com/paper")

    assert raised.value.code == "UNSUPPORTED_CONTENT"
    assert raised.value.status_code == 422


@pytest.mark.parametrize(
    "content_type",
    ["text/html; charset=utf-8", "application/xhtml+xml", "text/plain; charset=iso-8859-1"],
)
@responses.activate
def test_text_content_types_are_accepted(content_type: str) -> None:
    responses.add(
        responses.GET,
        "https://example.com/article",
        body="hello",
        content_type=content_type,
    )

    response = SafeSession().get("https://example.com/article")

    assert response.text == "hello"


@responses.activate
def test_timeout_is_mapped_to_scrape_timeout() -> None:
    class TimeoutAdapter(requests.adapters.BaseAdapter):
        def send(self, request: requests.PreparedRequest, **kwargs: object) -> None:
            raise requests.Timeout("too slow")

        def close(self) -> None:
            return None

    session = SafeSession(timeout_seconds=1)
    session.mount("https://", TimeoutAdapter())

    with pytest.raises(ScrapeTimeoutError) as raised:
        session.get("https://example.com/slow")

    assert raised.value.code == "SCRAPE_TIMEOUT"
    assert raised.value.status_code == 504
