"""Site icons copied out of Chrome, one PNG file per host."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from ..ports import Unavailable


class IconFolder:
    """Callers pass host names that were checked with domain.hosts.is_host, so a
    name can never point outside the folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def _file(self, host: str) -> Path:
        return self.folder / f"{host}.png"

    def has(self, host: str) -> bool:
        return self._file(host).is_file()

    def read(self, host: str) -> Optional[bytes]:
        return self._file(host).read_bytes() if self.has(host) else None

    def save(self, host: str, png: bytes) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            tmp = self._file(host).with_suffix(".tmp")
            tmp.write_bytes(png)
            os.replace(tmp, self._file(host))
        except OSError as exc:
            raise Unavailable(str(exc)) from exc
