"""Which saved site icon stands for which service, and which size of it to keep."""
from __future__ import annotations

from typing import Collection, Iterable, Iterator, Mapping, Optional

from .hosts import url_host
from .models import Account, ServiceEntry

ICON_BYTES = 200_000    # largest icon kept
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

Targets = Mapping[str, Collection[str]]


def icon_targets(services: Iterable[ServiceEntry], accounts: Iterable[Account]) -> dict[str, set[str]]:
    """Hosts that may be asked for, each with the other hosts its icon may come from."""
    targets: dict[str, set[str]] = {}
    for _name, url, hosts in services:
        key = url_host(url)
        if key:
            # An entry with a path is for a host the service shares, whose icon may be another's.
            targets.setdefault(key, set()).update(h for h in hosts if h and h != key and "/" not in h)
    for acc in accounts:
        key = url_host(acc.get("url"))
        if key:
            targets.setdefault(key, set())
    return targets


class IconVotes:
    """Counts, for each wanted host, the pages that use each icon."""

    def __init__(self, targets: Targets) -> None:
        self._exact: dict[str, str] = {}
        self._alias: dict[str, str] = {}
        self._suffix: list[tuple[str, str]] = []
        for key, others in targets.items():
            self._exact[key] = key
            for other in others:
                if other.startswith("."):
                    self._suffix.append((other, key))
                else:
                    self._alias.setdefault(other, key)
        # wanted host -> icon -> (how direct the match is, pages using the icon)
        self._votes: dict[str, dict[object, tuple[int, int]]] = {}

    def add(self, host: str, icon_id: object) -> None:
        """Record that a page on this host uses this icon."""
        key: Optional[str]
        key, direct = self._exact.get(host), 1
        if key is None:
            key, direct = self._alias.get(host), 0
        if key is None:
            key = next((k for s, k in self._suffix if host.endswith(s)), None)
        if key is None:
            return
        per = self._votes.setdefault(key, {})
        seen = per.get(icon_id, (0, 0))
        per[icon_id] = (max(seen[0], direct), seen[1] + 1)

    def ranked(self) -> Iterator[tuple[str, list[object]]]:
        """Each wanted host that was seen, with its icons, the best candidate first."""
        for key, per in self._votes.items():
            yield key, sorted(per, key=per.__getitem__, reverse=True)


def pick_bitmap(bitmaps: Iterable[tuple[Optional[int], object]]) -> Optional[bytes]:
    """The picture to keep out of one icon's sizes, or None when none is usable."""
    sizes = [(w or 0, d) for w, d in bitmaps
             if isinstance(d, bytes) and d.startswith(PNG_MAGIC) and len(d) <= ICON_BYTES]
    if not sizes:
        return None
    # The smallest picture that is still sharp at the sizes shown.
    sharp = [x for x in sizes if x[0] >= 32]
    return min(sharp)[1] if sharp else max(sizes)[1]
