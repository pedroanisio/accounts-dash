"""Suggest accounts to register, from the services each identity has visited."""
from __future__ import annotations

from ..domain.catalog import all_services, switcher
from ..domain.errors import UserError
from ..domain.hosts import is_under
from ..domain.matching import Match, ServiceIndex
from ..domain.validation import FIELD_LIMITS
from ..ports import Browser, HistoryReader, RegistryStore, Unavailable

MIN_VISITS = 3


def discover(store: RegistryStore, browser: Browser, history: HistoryReader) -> dict:
    """Suggest accounts from each profile's history: one for a service the identity uses,
    or one for each of its addresses where the service has an account per address.

    Only visit counts are kept, for the known services and those addresses of theirs.
    Nothing is stored and nothing leaves the machine.
    """
    if not browser.available:
        raise UserError("Chrome was not found on this machine.")
    data = store.read()
    services = all_services(data)
    index = ServiceIndex(services)
    urls = {name: url for name, url, _ in services}
    suggestions, skipped = [], []
    for prof in browser.profiles():
        found: dict[Match, list[int]] = {}
        try:
            for visit in history.visits(prof["dir"]):
                match = index.match(visit.host, visit.path)
                if match is None:
                    continue
                entry = found.setdefault(match, [0, 0])
                entry[0] += visit.count
                entry[1] = max(entry[1], visit.last)
        except Unavailable as exc:
            skipped.append({"profile": prof["dir"], "error": str(exc)})
            continue
        often = {match: seen for match, seen in found.items() if seen[0] >= MIN_VISITS}
        own = [acc for acc in data["accounts"] if acc["profile"] == prof["dir"]]
        named = {acc["service"].lower() for acc in own}
        # A service whose addresses were found is suggested by address, not once more as a whole.
        by_address = {match.service for match in often if match.address}
        for match, (visits, last) in often.items():
            if match.address:
                if any(is_under(acc["url"], match.address) for acc in own):
                    continue
            elif match.service.lower() in named or match.service in by_address:
                continue
            suggestions.append({"profile": prof["dir"], "service": match.service,
                                "label": match.label[:FIELD_LIMITS["label"]],
                                "url": match.address or urls[match.service],
                                "via": switcher(match.service, match.address) if match.address else "",
                                "visits": visits, "last_visit": last})
    suggestions.sort(key=lambda s: -s["visits"])
    return {"suggestions": suggestions, "skipped": skipped}
