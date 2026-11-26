"""Site icons for services without a bundled icon.

They are the icons the browser itself saved when the site was visited, copied
into a private cache.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Iterable

from ..domain.errors import NotFound
from ..domain.hosts import is_host
from ..domain.icons import icon_targets
from ..domain.models import Account, ServiceEntry
from ..ports import Browser, IconCache, IconSource, Unavailable

ICON_RETRY = 900        # seconds before looking again for an icon that was not found


class SiteIcons:
    def __init__(self, browser: Browser, source: IconSource, cache: IconCache,
                 retry_seconds: float = ICON_RETRY, clock: Callable[[], float] = time.time) -> None:
        self._browser, self._source, self._cache = browser, source, cache
        self._retry, self._clock = retry_seconds, clock
        self._lock = threading.Lock()
        self._missed: dict[str, float] = {}     # host -> when it was last looked for and not found

    def available(self, services: Iterable[ServiceEntry], accounts: Iterable[Account]) -> list[str]:
        """Hosts that have a saved site icon, looking in the browser for the ones not cached yet."""
        targets = icon_targets(services, accounts)
        with self._lock:
            have = {host for host in targets if self._cache.has(host)}
            now = self._clock()
            want = {host: others for host, others in targets.items()
                    if host not in have and now - self._missed.get(host, 0) > self._retry}
            if want and self._browser.available:
                for prof in self._browser.profiles():
                    if not want:
                        break
                    try:
                        for host, png in self._source.find(prof["dir"], want).items():
                            self._cache.save(host, png)
                            have.add(host)
                            del want[host]
                    except Unavailable:
                        continue
            for host in want:
                self._missed[host] = now
        return sorted(have)

    def picture(self, host: str) -> bytes:
        """The PNG kept for a host. The name is checked before any file is looked for."""
        png = self._cache.read(host) if is_host(host) else None
        if png is None:
            raise NotFound("No icon for this site.")
        return png
