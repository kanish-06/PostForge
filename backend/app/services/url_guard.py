"""Strict URL validation that blocks SSRF attempts.

The guard parses and rebuilds the URL instead of handing the raw string to
requests, then checks the hostname and every DNS answer. Callers should run this
sync function in a threadpool immediately before fetching, because
``socket.getaddrinfo`` can block.

Residual risk: DNS is resolved here and again by the HTTP client. A short-TTL
name could change answers between the two lookups (DNS rebinding). For a public
deployment, use an egress proxy or a client that pins the validated address;
this guard alone is not a complete SSRF defence.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import unicodedata
from urllib.parse import urlsplit, urlunsplit

from app.services.errors import URLNotAllowedError, URLUnreachableError

MAX_URL_LENGTH = 2_048
MAX_HOSTNAME_LENGTH = 253
ALLOWED_SCHEMES = frozenset({"http", "https"})
ALLOWED_PORTS = frozenset({80, 443})

_DOT_EQUIVALENTS = ("\u3002", "\uff0e", "\uff61")
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal")
_BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal"})
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_LEGACY_IPV4_RE = re.compile(
    r"^(?:[0-9]+|0[xX][0-9a-fA-F]+)(?:\.(?:[0-9]+|0[xX][0-9a-fA-F]+))*$"
)

# Keep the explicit ranges from the plan even though is_global already covers
# most of them; this makes the deny-list reviewable and independent of Python.
_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::/128",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )
)

_METADATA_IPS = frozenset(
    ipaddress.ip_address(address)
    for address in (
        "169.254.169.254",
        "169.254.169.253",
        "169.254.170.2",
        "100.100.100.200",
        "fd00:ec2::254",
    )
)


def validate_public_url(url: str) -> str:
    """Return a normalized, public HTTP(S) URL or raise a domain error."""

    if not isinstance(url, str) or not url:
        raise URLNotAllowedError()
    if len(url) > MAX_URL_LENGTH:
        raise URLNotAllowedError("That URL is too long.")
    if "\\" in url:
        raise URLNotAllowedError("Backslashes are not allowed in a URL.")
    if any(character.isspace() or ord(character) < 0x20 or ord(character) == 0x7F for character in url):
        raise URLNotAllowedError("Whitespace and control characters are not allowed in a URL.")

    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise URLNotAllowedError("That URL is malformed.") from exc

    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise URLNotAllowedError("Only http:// and https:// URLs are supported.")

    if parts.username is not None or parts.password is not None:
        raise URLNotAllowedError("Remove the username and password from the URL.")

    # Percent-encoded host tricks (including encoded backslashes and NULs) are
    # never valid in a hostname. Percent signs in the path or query are fine.
    if "%" in parts.netloc:
        raise URLNotAllowedError("Encoded characters are not allowed in the hostname.")

    try:
        host = parts.hostname
        explicit_port = parts.port
    except ValueError as exc:
        raise URLNotAllowedError("That URL has an invalid hostname or port.") from exc

    if host is None:
        raise URLNotAllowedError("That URL has no hostname.")
    if explicit_port is not None and explicit_port not in ALLOWED_PORTS:
        raise URLNotAllowedError("Only standard web ports (80 and 443) are supported.")

    normalized_host = _normalize_host(host)
    checked_host = _validate_host(normalized_host)

    netloc = f"[{checked_host}]" if ":" in checked_host else checked_host
    if explicit_port is not None:
        netloc = f"{netloc}:{explicit_port}"
    normalized_url = urlunsplit(
        (scheme, netloc, parts.path or "/", parts.query, "")
    )

    # Resolve after rebuilding so the exact host that requests will use is
    # checked. Every answer must be public, not just the first one.
    _resolve_and_validate(checked_host, explicit_port or _default_port(scheme))
    return normalized_url


def _normalize_host(host: str) -> str:
    for dot in _DOT_EQUIVALENTS:
        host = host.replace(dot, ".")
    host = unicodedata.normalize("NFKC", host).lower().rstrip(".")
    if not host or "%" in host:
        raise URLNotAllowedError("That URL has an invalid hostname.")
    return host


def _validate_host(host: str) -> str:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None

    if ip is not None:
        if not _is_public_ip(ip):
            raise URLNotAllowedError(
                "That URL points to a private or internal address, so it cannot be fetched."
            )
        return ip.compressed if isinstance(ip, ipaddress.IPv6Address) else str(ip)

    # Anything that still looks like a number is a legacy IPv4 spelling such as
    # 2130706433, 0x7f000001, 127.1, or 0177.0.0.1. Reject it rather than
    # relying on a resolver or HTTP client to interpret it differently.
    if _LEGACY_IPV4_RE.fullmatch(host):
        raise URLNotAllowedError("Use a normal domain name instead of a numeric host.")

    if len(host) > MAX_HOSTNAME_LENGTH:
        raise URLNotAllowedError("That hostname is too long.")
    if host in _BLOCKED_HOSTNAMES or any(
        host.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES
    ):
        raise URLNotAllowedError("Local and internal hostnames are not allowed.")
    if "." not in host:
        raise URLNotAllowedError("Single-word hostnames are not allowed.")

    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise URLNotAllowedError("That hostname cannot be encoded safely.") from exc

    if len(ascii_host) > MAX_HOSTNAME_LENGTH:
        raise URLNotAllowedError("That hostname is too long.")
    if ascii_host in _BLOCKED_HOSTNAMES or any(
        ascii_host.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES
    ):
        raise URLNotAllowedError("Local and internal hostnames are not allowed.")

    labels = ascii_host.split(".")
    if len(labels) < 2 or any(not _LABEL_RE.fullmatch(label) for label in labels):
        raise URLNotAllowedError("That hostname is not valid.")

    return ascii_host


def _default_port(scheme: str) -> int:
    return 443 if scheme == "https" else 80


def _resolve_and_validate(host: str, port: int) -> None:
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise URLUnreachableError() from exc

    if not addresses:
        raise URLUnreachableError()

    for *_, sockaddr in addresses:
        raw_address = sockaddr[0].split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(raw_address)
        except ValueError as exc:
            raise URLNotAllowedError("That hostname resolved to an invalid address.") from exc
        if not _is_public_ip(ip):
            raise URLNotAllowedError(
                "That hostname resolves to a private or internal address, so it cannot be fetched."
            )


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        if not _is_public_ip(ip.ipv4_mapped):
            return False

    if ip in _METADATA_IPS:
        return False
    if any(ip in network for network in _BLOCKED_NETWORKS):
        return False

    non_public_flags = (
        "is_private",
        "is_loopback",
        "is_link_local",
        "is_multicast",
        "is_reserved",
        "is_unspecified",
        "is_site_local",
    )
    if any(getattr(ip, flag, False) for flag in non_public_flags):
        return False
    return bool(ip.is_global)
