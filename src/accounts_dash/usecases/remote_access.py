"""Who may use the dashboard from another device, when a tunnel gives it a public address.

On this computer the dashboard asks nobody who they are: it listens on 127.0.0.1 only. A tunnel
makes it answer anyone on the internet who has its address, so a request that comes through the
tunnel must show the key that was made when the server started. The key is given once, on the
sign-in page, in exchange for a session that the browser then sends with each request. Both are
kept in memory only: they end with the server.
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Callable

from ..domain.errors import Conflict, UserError

MAX_WRONG = 5           # wrong keys in a row before sign-in closes for a while
CLOSED_SECONDS = 60
MAX_SESSIONS = 16       # the oldest is forgotten when there are more


def _token() -> str:
    return secrets.token_urlsafe(24)        # 192 random bits, in letters, digits, "-" and "_"


def _same(one: str, other: str) -> bool:
    """Compared in a time that does not tell how much of the text was right."""
    return secrets.compare_digest(one.encode(), other.encode())


class RemoteAccess:
    def __init__(self, now: Callable[[], float] = time.monotonic, token: Callable[[], str] = _token) -> None:
        self._now = now
        self._token = token
        self.key = token()
        self.host = ""                      # the tunnel's host name, in lower case; "" until the tunnel has one
        self._sessions: list[str] = []
        self._wrong = 0
        self._closed_until = 0.0
        self._lock = threading.Lock()

    def publish(self, host: str) -> None:
        """From now on, requests that name this host are the tunnel's."""
        self.host = host.lower()

    @property
    def link(self) -> str:
        """The address that signs a browser in. The key is after the “#”, the part of an address
        that a browser keeps to itself: it is in no request, so in no log on the way."""
        return f"https://{self.host}/enter#key={self.key}"

    def enter(self, key: object) -> str:
        """→ a new session, for the right key.

        A few wrong keys close sign-in for a minute. The key is far too long to guess; this only
        keeps someone who found the address from trying without end. It also means that such a
        person can keep others from signing in, which a new tunnel, with a new address, ends.
        """
        with self._lock:
            if self._now() < self._closed_until:
                raise Conflict("Too many wrong keys. Try again in a minute.")
            if not isinstance(key, str) or not _same(key, self.key):
                self._wrong += 1
                if self._wrong >= MAX_WRONG:
                    self._wrong = 0
                    self._closed_until = self._now() + CLOSED_SECONDS
                raise UserError("That is not the key.")
            self._wrong = 0
            session = self._token()
            self._sessions.append(session)
            del self._sessions[:-MAX_SESSIONS]
            return session

    def allows(self, session: str) -> bool:
        with self._lock:
            return any(_same(session, known) for known in self._sessions)
