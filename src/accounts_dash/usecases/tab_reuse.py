"""Reusing a tab that is already on an account's site.

Chrome cannot be asked from outside which tabs are open. So an account is opened
through a short-lived address of the server's own, which carries a ticket. Where
the helper extension is installed, it marks the request for that address; the tab
is then left empty and the helper switches to a tab already on the site, or loads
the account in the empty tab. Without the helper the address forwards to the account.
An account with an address to open through is loaded and forwarded there instead.
"""
from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from ..domain.errors import Conflict, NotFound
from ..domain.hosts import url_host
from ..domain.models import Account
from ..ports import Browser, HelperLog

TICKET_SECONDS = 30
HELPER_SECONDS = 3          # how long the helper has to pick up a request it marked


def _start_timer(seconds: float, action: Callable[[], None]) -> None:
    timer = threading.Timer(seconds, action)
    timer.daemon = True
    timer.start()


@dataclass
class Ticket:
    account_id: str
    profile: str
    url: str            # the account's address: a tab on it is reused
    start: str          # what a new tab is given
    strict: bool        # only a tab on the account's own address may be reused
    expires: float
    state: str = "new"  # new -> waiting -> claimed or fallback


class TabReuse:
    def __init__(self, browser: Browser, helper_log: HelperLog,
                 notify: Callable[[str], None] = lambda message: None,
                 helper_seconds: float = HELPER_SECONDS, ticket_seconds: float = TICKET_SECONDS,
                 clock: Callable[[], float] = time.time,
                 start_timer: Callable[[float, Callable[[], None]], None] = _start_timer) -> None:
        self._browser, self._helper_log, self._notify = browser, helper_log, notify
        self._helper_seconds, self._ticket_seconds = helper_seconds, ticket_seconds
        self._clock, self._start_timer = clock, start_timer
        self._tickets: dict[str, Ticket] = {}
        self._lock = threading.Lock()

    def issue(self, acc: Account, accounts: Sequence[Account]) -> str:
        """A ticket for opening this account; returns its token."""
        host = url_host(acc["url"])
        now = self._clock()
        token = secrets.token_urlsafe(16)
        with self._lock:
            for old in [t for t, ticket in self._tickets.items() if ticket.expires < now]:
                del self._tickets[old]
            self._tickets[token] = Ticket(
                account_id=acc["id"], profile=acc["profile"], url=acc["url"],
                start=acc.get("via") or acc["url"], expires=now + self._ticket_seconds,
                # Another account on the same site and identity: only a tab on this
                # account's own address may be reused.
                strict=any(other["id"] != acc["id"] and other["profile"] == acc["profile"]
                           and url_host(other["url"]) == host for other in accounts))
        return token

    def _find(self, account_id: str, token: Optional[str]) -> Optional[Ticket]:
        with self._lock:
            ticket = self._tickets.get(token or "")
            if ticket and ticket.account_id == account_id and ticket.expires >= self._clock():
                return ticket
        return None

    def arrive(self, account_id: str, token: Optional[str], helper: bool) -> Optional[str]:
        """The browser asked for a ticket's address. Returns the address to send it
        on to, or None when the helper marked the request and will take it from here."""
        ticket = self._find(account_id, token)
        if not ticket:
            raise NotFound("This link has expired.")
        self._helper_log.note(ticket.profile, helper)
        if not helper:
            return ticket.start
        with self._lock:
            wait = ticket.state == "new"
            if wait:
                ticket.state = "waiting"
        if wait:
            self._start_timer(self._helper_seconds, lambda: self._fallback(ticket))
        return None

    def claim(self, account_id: str, token: Optional[str], helper: bool, knows_start: bool = False) -> Ticket:
        """The helper asks what to open for a ticket."""
        ticket = self._find(account_id, token)
        if not ticket or not helper:
            raise NotFound("Not found.")
        # A helper installed before accounts could be opened through another address
        # would load the account's own address in the new tab.
        outdated = ticket.start != ticket.url and not knows_start
        with self._lock:
            if ticket.state == "fallback":
                raise Conflict("Already opened in a new tab.")
            ticket.state = "fallback" if outdated else "claimed"
        if outdated:
            self._notify("the helper is an older version; opened a new tab")
            self._browser.launch(ticket.profile, ticket.start)
            raise Conflict("Opened in a new tab.")
        return ticket

    def _fallback(self, ticket: Ticket) -> None:
        """The helper did not pick the ticket up in time: open the account as without it."""
        with self._lock:
            if ticket.state != "waiting":
                return
            ticket.state = "fallback"
        self._notify("helper did not answer; opened a new tab")
        self._browser.launch(ticket.profile, ticket.start)
