"""Which profiles last opened an account through the tab helper, as a small JSON file."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path


class HelperFile:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def seen(self) -> dict[str, bool]:
        """{profile directory: whether its last opening went through the helper}."""
        try:
            seen = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in seen.items() if isinstance(v, bool)} if isinstance(seen, dict) else {}

    def note(self, profile: str, present: bool) -> None:
        with self._lock:
            seen = self.seen()
            if seen.get(profile) is present:
                return
            seen[profile] = present
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(seen))
            os.replace(tmp, self.path)
