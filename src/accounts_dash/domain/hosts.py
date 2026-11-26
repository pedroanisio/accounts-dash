"""Host names taken from URLs."""
from __future__ import annotations

import re
import urllib.parse

HOST_RE = re.compile(r"(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*")


def is_host(text: str) -> bool:
    return bool(HOST_RE.fullmatch(text))


def url_host(url: str | None) -> str:
    """The host of a URL when it is a plain host name, otherwise ""."""
    try:
        host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    except ValueError:
        return ""
    return host if is_host(host) else ""


def https_host(url: str) -> str:
    """The host of a URL already known to start with https://, as Chrome stores it."""
    return url[8:].split("/", 1)[0].split(":", 1)[0].lower()


def https_page(url: str) -> tuple[str, str]:
    """The host of such a URL, and what follows the host up to the “?” or “#”."""
    host, _, path = re.split("[?#]", url[8:], maxsplit=1)[0].partition("/")
    return host.split(":", 1)[0].lower(), path


def _host_and_parts(url: str) -> tuple[str, list[str]]:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return "", []
    return (parsed.hostname or "").lower(), [part for part in parsed.path.split("/") if part]


def is_under(url: str, address: str) -> bool:
    """Whether a URL is the address or a page under it, on the same host."""
    (host, parts), (base_host, base) = _host_and_parts(url), _host_and_parts(address)
    return bool(host) and host == base_host and parts[:len(base)] == base
