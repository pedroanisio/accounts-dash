"""What the use cases need from the outside world.

Each interface is small and named after what the use cases ask for, not after the
thing that answers. The real implementations are in adapters/; the tests pass
in-memory ones. A class does not have to inherit from these to be accepted: it
only has to have the same methods.
"""
from __future__ import annotations

from pathlib import Path
from typing import Collection, ContextManager, Iterable, Mapping, NamedTuple, Optional, Protocol

from .domain.models import Profile, Registry


class Unavailable(Exception):
    """A file outside the registry could not be read or written. The caller may carry on without it."""


class RegistryStore(Protocol):
    """Where the registry is kept."""

    @property
    def location(self) -> str:
        """Where the registry is, in words to show the person."""

    def read(self) -> Registry:
        """A copy of the registry as it is now. Changes to it are not saved."""

    def transaction(self) -> ContextManager[Registry]:
        """The registry, to change. It is saved when the block ends without an error,
        and left as it was otherwise. Nobody else can change it meanwhile."""

    def backup(self, label: str) -> Optional[str]:
        """Inside a transaction: keep a copy of the registry as it was saved last.
        Returns where the copy is, or None when there was nothing to copy."""


class Browser(Protocol):
    """The browser whose profiles are the identities."""

    @property
    def available(self) -> bool: ...

    @property
    def label(self) -> Optional[str]:
        """The browser's name, or None when none was found."""

    def profiles(self) -> list[Profile]: ...

    def launch(self, profile: str, url: Optional[str] = None,
               new_window: bool = False, app: bool = False) -> None: ...

    def extension_folder(self, source: Path) -> Path:
        """The tab helper extension, in a folder the browser is able to read."""


class Visit(NamedTuple):
    host: str
    count: int
    last: int           # seconds since 1970, 0 when not known
    path: str = ""      # what follows the host, without what comes after “?” or “#”


class HistoryReader(Protocol):
    def visits(self, profile: str) -> Iterable[Visit]:
        """The https pages a profile visited. Raises Unavailable when its history cannot be read."""


class IconSource(Protocol):
    def find(self, profile: str, targets: Mapping[str, Collection[str]]) -> dict[str, bytes]:
        """PNG pictures the profile saved for the wanted hosts (see domain.icons.icon_targets).
        Raises Unavailable when its icons cannot be read."""


class IconCache(Protocol):
    def has(self, host: str) -> bool: ...

    def read(self, host: str) -> Optional[bytes]: ...

    def save(self, host: str, png: bytes) -> None:
        """Raises Unavailable when the picture cannot be kept."""


class HelperLog(Protocol):
    """Which profiles opened their last account through the tab helper."""

    def seen(self) -> dict[str, bool]: ...

    def note(self, profile: str, present: bool) -> None: ...


class Tunnel(Protocol):
    """A public address for the dashboard, for as long as the server runs."""

    def start(self, port: int) -> str:
        """→ the host name that now reaches the dashboard on this port. Raises UserError when there is none."""
        ...

    def stop(self) -> None: ...
