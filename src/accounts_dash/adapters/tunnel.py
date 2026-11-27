"""A Cloudflare quick tunnel: a public https address that Cloudflare forwards to this computer.

`cloudflared tunnel --url http://127.0.0.1:<port>` asks Cloudflare for an address under
trycloudflare.com, with no Cloudflare account, and says which it got among the lines it prints.
The address lasts as long as that process, and each run gets another one. Cloudflare ends the
https connection on its side: it can read what passes through.
"""
from __future__ import annotations

import collections
import re
import shutil
import subprocess
import threading
from typing import Callable, Optional

from ..domain.errors import UserError

COMMAND = "cloudflared"
# The address stands alone among what cloudflared prints. It also names https://api.trycloudflare.com,
# inside quotes, when it could not get an address from there.
ADDRESS = re.compile(r"(?<!\S)https://(?!api\.)([a-z0-9-]+\.trycloudflare\.com)(?!\S)")
START_SECONDS = 30
STOP_SECONDS = 5


class CloudflareTunnel:
    def __init__(self, command: Optional[str] = None, notify: Callable[[str], None] = lambda message: None,
                 start_seconds: float = START_SECONDS) -> None:
        self._command = command or COMMAND
        self._notify = notify
        self._start_seconds = start_seconds
        self._process: Optional[subprocess.Popen] = None
        self._host = ""
        self._said: collections.deque[str] = collections.deque(maxlen=5)   # its last lines, for when it fails
        self._known = threading.Event()         # it gave an address, or ended
        self._stopping = False

    def start(self, port: int) -> str:
        """→ the host name the dashboard on this port now answers to. Raises UserError when there is none."""
        path = shutil.which(self._command)
        if not path:
            raise UserError(f"“{self._command}” was not found. A tunnel needs Cloudflare's cloudflared "
                            "(https://github.com/cloudflare/cloudflared); install it, or name the program "
                            "in ACCOUNTS_DASH_CLOUDFLARED.")
        try:
            self._process = subprocess.Popen(
                [path, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        except OSError as exc:
            raise UserError(f"“{path}” could not be started: {exc.strerror}.")
        threading.Thread(target=self._listen, args=(self._process,), daemon=True).start()
        self._known.wait(self._start_seconds)
        if not self._host:
            said = " | ".join(self._said) or "it printed nothing"
            self.stop()
            raise UserError(f"cloudflared gave no address for the tunnel. Its last lines: {said}")
        return self._host

    def _listen(self, process: subprocess.Popen) -> None:
        # Read to the end even after the address was found: a pipe nobody reads fills up, and cloudflared would wait on it.
        assert process.stdout is not None
        with process.stdout:
            for line in process.stdout:
                if self._host:
                    continue
                self._said.append(line.strip())
                found = ADDRESS.search(line)
                if found:
                    self._host = found.group(1)
                    self._known.set()
        self._known.set()
        if self._host and not self._stopping:
            self._notify("the tunnel is closed: cloudflared ended. The dashboard still answers on this computer.")

    def stop(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        self._stopping = True
        process.terminate()
        try:
            process.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
