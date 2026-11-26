"""Suggest accounts to register, from the services each identity has visited."""
from __future__ import annotations

from typing import Iterable

from ..domain.catalog import all_services
from ..domain.errors import UserError
from ..domain.models import ServiceEntry
from ..ports import Browser, HistoryReader, RegistryStore, Unavailable

MIN_VISITS = 3


def host_index(services: Iterable[ServiceEntry]) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """Service names by exact host, and by host ending."""
    exact: dict[str, str] = {}
    suffix: list[tuple[str, str]] = []
    for name, _url, hosts in services:
        for host in hosts:
            if host.startswith("."):
                suffix.append((host, name))
            elif host:
                exact.setdefault(host, name)  # a built-in keeps its host
    return exact, suffix


def discover(store: RegistryStore, browser: Browser, history: HistoryReader) -> dict:
    """Suggest (identity, service) pairs from each profile's history.

    Only visit counts for the hosts of known services are kept. Nothing is
    stored and nothing leaves the machine.
    """
    if not browser.available:
        raise UserError("Chrome was not found on this machine.")
    data = store.read()
    services = all_services(data)
    have = {(a["profile"], a["service"].lower()) for a in data["accounts"]}
    exact, suffix = host_index(services)
    urls = {name: url for name, url, _ in services}
    suggestions, skipped = [], []
    for prof in browser.profiles():
        found: dict[str, list[int]] = {}
        try:
            for visit in history.visits(prof["dir"]):
                name = exact.get(visit.host)
                if name is None:
                    name = next((n for s, n in suffix if visit.host.endswith(s)), None)
                if name is None:
                    continue
                entry = found.setdefault(name, [0, 0])
                entry[0] += visit.count
                entry[1] = max(entry[1], visit.last)
        except Unavailable as exc:
            skipped.append({"profile": prof["dir"], "error": str(exc)})
            continue
        for name, (visits, last) in found.items():
            if visits < MIN_VISITS or (prof["dir"], name.lower()) in have:
                continue
            suggestions.append({"profile": prof["dir"], "service": name, "url": urls[name],
                                "visits": visits, "last_visit": last})
    suggestions.sort(key=lambda s: -s["visits"])
    return {"suggestions": suggestions, "skipped": skipped}
