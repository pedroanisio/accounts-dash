"""Short names for identities."""
from __future__ import annotations

from ..domain.validation import clean_nick, known_profile
from ..ports import Browser, RegistryStore


def set_short_name(store: RegistryStore, browser: Browser, profile: object, name: object) -> str:
    """Give the identity a short name, or take it away with an empty one."""
    name = clean_nick(name)
    folder = known_profile(profile, browser.profiles())
    with store.transaction() as data:
        if name:
            data["identities"][folder] = name
        else:
            data["identities"].pop(folder, None)
    return name
