"""The registry as one JSON file, guarded by a lock file next to it."""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
from pathlib import Path
from typing import Iterator, Optional

from ..domain.errors import UserError
from ..domain.models import Registry
from ..domain.registry import new_registry, upgrade


class JsonStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    @property
    def location(self) -> str:
        return str(self.path)

    def read(self) -> Registry:
        with self._locked(fcntl.LOCK_SH):
            return self._load()

    @contextlib.contextmanager
    def transaction(self) -> Iterator[Registry]:
        with self._locked(fcntl.LOCK_EX):
            data = self._load()
            yield data
            # Reached only when the block ended without an error. The new file
            # replaces the old one in a single step, so a crash leaves one or the other.
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            os.replace(tmp, self.path)

    def backup(self, label: str) -> Optional[str]:
        if not self.path.is_file():
            return None
        copy = self.path.with_name(f"{self.path.stem}.{label}.json")
        shutil.copyfile(self.path, copy)
        return str(copy)

    @contextlib.contextmanager
    def _locked(self, mode: int) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, mode)
            yield

    def _load(self) -> Registry:
        try:
            data = json.loads(self.path.read_text())
        except FileNotFoundError:
            data = new_registry()
        except ValueError as exc:
            raise UserError(f"{self.path} is not valid JSON: {exc}")
        try:
            return upgrade(data)
        except UserError as exc:
            raise UserError(f"{self.path} is not a registry this tool can use. {exc}")
