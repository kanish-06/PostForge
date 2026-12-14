"""Tests for the SSRF-resistant URL guard. No network access is allowed here."""

from __future__ import annotations

import socket

import pytest

from app.services.errors import URLNotAllowedError, URLUnreachableError
from app.services.url_guard import validate_public_url

PUBLIC_IP = "93.184.216.34"


def _public_dns(host: str, port: int, *args: object, **kwargs: object) -> list[tuple]:
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port))]


@pytest.fixture
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", _public_dns)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://127.0.0.1:8000/api/health",
        "http://10.0.0.5/",
        "http://192.168.1.10/",
        "http://172.16.0.5/",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.100.100.200/",
        "http://0.0.0.0/",
        "http://[::1]/",
        "http://[fc00::1]/",
        "http://[fe80::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://2130706433/",
        "http://0x7f000001/",
        "http://127.1/",
        "http://0177.0.0.1/",
        "http://localhost/",
        "http://localhost./",
        "http://foo.localhost/",
        "http://printer.local/",
        "http://metadata.google.internal/",
        "http://intranet/",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "data:text/html,<h1>x</h1>",
        "http://user:pass@example.com/",
        "http://user@example.com/",
        "http://example.com:8080/",
        "http://example.com:22/",
        "http://example.com\\@127.0.0.1/",
        "http://example.com /article",
        "http://[::1",
        "http://example.com%00.evil/",
        "example.com/article",
        "http:///article",
        "http://example.com:abc/",
        "http://example.com:99999/",
        "http://-bad.example.com/",
    ],
)
def test_bad_urls_are_rejected_before_dns(
    monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    def unexpected_dns(*args: object, **kwargs: object) -> list[tuple]:
        raise AssertionError(f"DNS must not run for rejected URL: {url}")

    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", unexpected_dns)

    with pytest.raises(URLNotAllowedError) as raised:
        validate_public_url(url)

    assert raised.value.code == "URL_NOT_ALLOWED"
    assert raised.value.status_code == 422


def test_valid_public_url_is_normalized(public_dns: None) -> None:
    result = validate_public_url("HTTPS://Example.COM/article?x=1#part")

    assert result == "https://example.com/article?x=1"


def test_explicit_standard_port_is_kept(public_dns: None) -> None:
    assert validate_public_url("http://example.com:80/article") == (
        "http://example.com:80/article"
    )
    assert validate_public_url("https://example.com:443/article") == (
        "https://example.com:443/article"
    )


def test_idna_hostname_is_punycoded(public_dns: None) -> None:
    assert validate_public_url("https://bücher.example/artikel") == (
        "https://xn--bcher-kva.example/artikel"
    )


def test_trailing_dot_hostname_is_normalized(public_dns: None) -> None:
    assert validate_public_url("https://example.com./article") == (
        "https://example.com/article"
    )


def test_hostname_resolving_to_private_address_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def private_dns(host: str, port: int, *args: object, **kwargs: object) -> list[tuple]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", port))]

    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", private_dns)

    with pytest.raises(URLNotAllowedError):
        validate_public_url("https://looks-public.example/article")


def test_mixed_public_and_private_dns_answers_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def mixed_dns(host: str, port: int, *args: object, **kwargs: object) -> list[tuple]:
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC_IP, port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.20", port)),
        ]

    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", mixed_dns)

    with pytest.raises(URLNotAllowedError):
        validate_public_url("https://mixed.example/article")


def test_dns_failure_is_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    def failed_dns(*args: object, **kwargs: object) -> list[tuple]:
        raise socket.gaierror("name or service not known")

    monkeypatch.setattr("app.services.url_guard.socket.getaddrinfo", failed_dns)

    with pytest.raises(URLUnreachableError) as raised:
        validate_public_url("https://missing.example/article")

    assert raised.value.code == "URL_UNREACHABLE"
    assert raised.value.status_code == 422
