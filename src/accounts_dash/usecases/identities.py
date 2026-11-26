"""Short names for identities."""
from __future__ import annotations

from ..domain.errors import UserError
from ..domain.validation import clean_nick
from ..ports import Browser, RegistryStore


def set_short_name(store: RegistryStore, browser: Browser, profile: object, name: object) -> str:
    """Give the identity a short name, or take it away with an empty one."""
    name = clean_nick(name)
    if profile not in {p["dir"] for p in browser.profiles()}:
        raise UserError("Unknown Chrome profile.")
    with store.transaction() as data:
        if name:
            data["identities"][profile] = name  # type: ignore[index]
        else:
            data["identities"].pop(profile, None)  # type: ignore[arg-type]
    return name
