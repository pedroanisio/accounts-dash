"""Site icons Chrome saved in a profile's Favicons file. Nothing is fetched from the network."""
from __future__ import annotations

import sqlite3
from typing import Collection, Mapping, Optional

from ..domain.hosts import https_host
from ..domain.icons import IconVotes, pick_bitmap
from ..ports import Unavailable
from ._sqlite import snapshot
from .chrome import ChromeInstall


class ChromeFavicons:
    def __init__(self, install: Optional[ChromeInstall]) -> None:
        self.install = install

    def find(self, profile: str, targets: Mapping[str, Collection[str]]) -> dict[str, bytes]:
        if not self.install:
            return {}
        src = self.install.profile_file(profile, "Favicons")
        if not src.is_file():
            return {}
        found: dict[str, bytes] = {}
        try:
            with snapshot(src) as con:
                votes = IconVotes(targets)
                rows = con.execute("SELECT page_url, icon_id FROM icon_mapping WHERE page_url LIKE 'https://%'")
                for page, icon_id in rows:
                    votes.add(https_host(page), icon_id)
                for host, icon_ids in votes.ranked():
                    for icon_id in icon_ids:
                        png = pick_bitmap(con.execute(
                            "SELECT width, image_data FROM favicon_bitmaps "
                            "WHERE icon_id = ? AND image_data IS NOT NULL", (icon_id,)).fetchall())
                        if png is not None:
                            found[host] = png
                            break
        except (OSError, sqlite3.Error) as exc:
            raise Unavailable(str(exc)) from exc
        return found
