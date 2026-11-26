"""Which service a visited page belongs to, and which of that service's addresses it is under."""
from __future__ import annotations

import re
from typing import Iterable, NamedTuple, Optional

from .models import ServiceEntry


class Match(NamedTuple):
    service: str
    address: str    # the address the page is under, or "" when the host as a whole is the service's
    label: str      # what tells this address from the service's other ones, or ""


class _Rule(NamedTuple):
    host: str                               # a host, or ".ending" for any host that ends so
    parts: tuple[re.Pattern[str], ...]      # one per part of the path; none when the whole host counts
    service: str


class ServiceIndex:
    """The services by the pages that are theirs.

    Each entry in a service's host list is a host, or a host and the start of a path:

        "github.com"                                the whole host
        ".sentry.io"                                any host that ends so
        ".atlassian.net/wiki"                       only what is under /wiki there
        "studio.youtube.com/channel/(UC[\\w-]{22})" one address for each channel

    Each part of a path is a regular expression that one whole part of the visited path must match.
    A page is given to the entry with the longest path that fits it, an exact host before an ending,
    and then to the service listed first. An entry with a path stands for one account per address that
    was visited: the match says which address, and labels it with what the parentheses caught, or else
    with what came before the ending of the host.
    """

    def __init__(self, services: Iterable[ServiceEntry]) -> None:
        self._exact: dict[str, list[_Rule]] = {}
        self._endings: list[_Rule] = []
        for name, _url, entries in services:
            for entry in entries:
                host, _, path = entry.partition("/")
                if not host:
                    continue
                rule = _Rule(host, tuple(re.compile(part) for part in path.split("/") if part), name)
                (self._endings if host.startswith(".") else self._exact.setdefault(host, [])).append(rule)
        # The sort keeps the order of the services among entries with paths of the same length.
        for rules in (*self._exact.values(), self._endings):
            rules.sort(key=lambda rule: -len(rule.parts))

    def match(self, host: str, path: str = "") -> Optional[Match]:
        """The service a page is on, from its host and what follows the host, or None."""
        rules = [*self._exact.get(host, ()), *(rule for rule in self._endings if host.endswith(rule.host))]
        if not rules:
            return None
        parts = [part for part in path.split("/") if part]
        for rule in rules:
            found = _fit(rule, host, parts)
            if found:
                return found
        return None


def _fit(rule: _Rule, host: str, parts: list[str]) -> Optional[Match]:
    if not rule.parts:
        return Match(rule.service, "", "")
    if len(parts) < len(rule.parts):
        return None
    caught: list[str] = []
    for pattern, part in zip(rule.parts, parts):
        fit = pattern.fullmatch(part)
        if not fit:
            return None
        caught += [text for text in fit.groups() if text]
    label = " ".join(caught) or (host[:-len(rule.host)] if rule.host.startswith(".") else "")
    return Match(rule.service, f"https://{host}/{'/'.join(parts[:len(rule.parts)])}", label)
