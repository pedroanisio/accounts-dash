"""Visit counts from a Chrome profile's History file."""
from __future__ import annotations

import sqlite3
from typing import Iterator, Optional

from ..domain.hosts import https_page
from ..ports import Unavailable, Visit
from ._sqlite import snapshot
from .chrome import ChromeInstall

CHROME_EPOCH = 11_644_473_600   # Chrome stores microseconds since 1601-01-01


class ChromeHistory:
    def __init__(self, install: Optional[ChromeInstall]) -> None:
        self.install = install

    def visits(self, profile: str) -> Iterator[Visit]:
        if not self.install:
            return
        src = self.install.profile_file(profile, "History")
        if not src.is_file():
            return
        try:
            with snapshot(src) as con:
                rows = con.execute(
                    "SELECT url, visit_count, last_visit_time FROM urls "
                    "WHERE url LIKE 'https://%'")
                for url, visits, last in rows:
                    host, path = https_page(url)
                    yield Visit(host, visits or 0,
                                int(last / 1_000_000 - CHROME_EPOCH) if last else 0, path)
        except (OSError, sqlite3.Error) as exc:
            raise Unavailable(str(exc)) from exc
