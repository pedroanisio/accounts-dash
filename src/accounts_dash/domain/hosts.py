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
