"""In-memory stand-ins for the interfaces in accounts_dash/ports.py."""
from __future__ import annotations

import contextlib
import copy
import sys

from accounts_dash.domain.errors import UserError
from accounts_dash.domain.registry import new_registry, upgrade
from accounts_dash.ports import Unavailable, Visit

WORK = {"dir": "Default", "name": "Work", "email": "work@example.com", "domain": "example.com", "managed": True}
HOME = {"dir": "Profile 1", "name": "Home", "email": "me@example.org", "domain": "", "managed": False}


class MemoryStore:
    location = "memory"

    def __init__(self, data=None):
        self.data = upgrade(data or new_registry())
        self.saves = 0
        self.fail_on_save = False
        self.backups = []

    def read(self):
        return copy.deepcopy(self.data)

    @contextlib.contextmanager
    def transaction(self):
        work = copy.deepcopy(self.data)
        yield work
        if self.fail_on_save:
            raise OSError("No space left on device")
        self.data = work
        self.saves += 1

    def backup(self, label):
        self.backups.append(copy.deepcopy(self.data))
        return f"memory.{label}"


class FakeBrowser:
    def __init__(self, profiles=(WORK, HOME), available=True):
        self._profiles = [dict(p) for p in profiles]
        self.available = available
        self.label = "Fake" if available else None
        self.launched = []      # (profile, url, new_window, app)

    def profiles(self):
        return [dict(p) for p in self._profiles]

    def launch(self, profile, url=None, new_window=False, app=False):
        if not self.available:
            raise UserError("Chrome was not found on this machine.")
        self.launched.append((profile, url, new_window, app))

    def extension_folder(self, source):
        return source


class FakeHistory:
    """visits: {profile: [(host, count, last)]}; a profile in `broken` cannot be read."""

    def __init__(self, visits=None, broken=()):
        self._visits, self._broken = visits or {}, set(broken)

    def visits(self, profile):
        if profile in self._broken:
            raise Unavailable("file is not a database")
        return [Visit(*v) for v in self._visits.get(profile, [])]


class FakeIconSource:
    """icons: {profile: {host: png}}; counts how often it was asked."""

    def __init__(self, icons=None, broken=()):
        self._icons, self._broken = icons or {}, set(broken)
        self.asked = []

    def find(self, profile, targets):
        self.asked.append((profile, sorted(targets)))
        if profile in self._broken:
            raise Unavailable("unreadable")
        return {h: png for h, png in self._icons.get(profile, {}).items() if h in targets}


class MemoryIconCache:
    def __init__(self):
        self.files = {}

    def has(self, host):
        return host in self.files

    def read(self, host):
        return self.files.get(host)

    def save(self, host, png):
        self.files[host] = png


class MemoryHelperLog:
    def __init__(self):
        self.profiles = {}

    def seen(self):
        return dict(self.profiles)

    def note(self, profile, present):
        self.profiles[profile] = present


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def stored(id="a", **more):
    """An account as the first version wrote it to the registry: no groups, tags or counters."""
    return {"id": id, "service": "GitHub", "profile": "Default", "url": "https://github.com/", **more}


FILLED = {"label": "", "project": "", "env": "", "via": "", "switch_to": "", "login": "", "notes": "", "groups": [], "tags": [],
          "created": 0, "last_opened": 0, "open_count": 0}     # what reading the registry adds to it


def account(service="GitHub", profile="Default", url="https://github.com/", **more):
    return {"service": service, "profile": profile, "url": url, **more}


# What cloudflared prints when Cloudflare gave it an address, and when it did not.
TUNNEL_HOST = "seasonal-deck-organisms-sf.trycloudflare.com"
CLOUDFLARED_SAYS = [
    "2026-11-26T22:10:00Z INF Thank you for trying Cloudflare Tunnel. Doing so, without a Cloudflare account, is a quick way to experiment",
    "2026-11-26T22:10:00Z INF Requesting new quick Tunnel on trycloudflare.com...",
    "2026-11-26T22:10:02Z INF +--------------------------------------------------------------------------------------------+",
    "2026-11-26T22:10:02Z INF |  Your quick Tunnel has been created! Visit it at (it may take some time to be reachable):  |",
    f"2026-11-26T22:10:02Z INF |  https://{TUNNEL_HOST}                                      |",
    "2026-11-26T22:10:02Z INF +--------------------------------------------------------------------------------------------+",
    "2026-11-26T22:10:02Z INF Registered tunnel connection connIndex=0",
]
CLOUDFLARED_FAILS = [
    "2026-11-26T22:10:00Z INF Requesting new quick Tunnel on trycloudflare.com...",
    'failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel": dial tcp: lookup api.trycloudflare.com: no such host',
]


def fake_cloudflared(folder, says=CLOUDFLARED_SAYS, stays=True):
    """A program to run in place of cloudflared → its path. It writes what it was started with to
    <its path>.args and prints these lines; then it waits to be stopped, or ends at once."""
    path = folder / "cloudflared"
    path.write_text(f"#!{sys.executable}\n"
                    "import json, sys, time\n"
                    f"open({str(path) + '.args'!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                    f"for line in {list(says)!r}:\n"
                    "    print(line, file=sys.stderr, flush=True)\n"
                    + ("time.sleep(60)\n" if stays else "sys.exit(1)\n"))
    path.chmod(0o700)
    return path
