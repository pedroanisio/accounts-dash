"""Reading one of Chrome's databases without touching it."""
from __future__ import annotations

import contextlib
import shutil
import sqlite3
import tempfile
import urllib.parse
from pathlib import Path
from typing import Iterator


@contextlib.contextmanager
def snapshot(path: Path) -> Iterator[sqlite3.Connection]:
    """A read-only connection to a temporary copy of the file. Chrome keeps the
    original locked while it runs; the copy is deleted when the block ends."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / path.name
        shutil.copyfile(path, copy)
        uri = "file:" + urllib.parse.quote(str(copy)) + "?mode=ro&immutable=1"
        con = sqlite3.connect(uri, uri=True)
        try:
            yield con
        finally:
            con.close()
