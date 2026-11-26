"""The registry as a whole: its starting state, its format upgrades, and group membership."""
from __future__ import annotations

import secrets

from .models import Account, Registry
from .validation import id_list

VERSION = 2


def new_id() -> str:
    return secrets.token_hex(4)


def new_registry() -> Registry:
    return {"version": VERSION, "accounts": []}


def upgrade(data: Registry) -> Registry:
    """Bring a registry written by an older version up to the current format, in place."""
    # Registries written before groups, tags and custom services existed.
    data.setdefault("groups", [])
    data.setdefault("services", [])
    for acc in data["accounts"]:
        acc.setdefault("groups", [])
        acc.setdefault("tags", [])
    # Short names for identities, by Chrome profile folder.
    if not isinstance(data.get("identities"), dict):
        data["identities"] = {}
    # Until version 2 groups were shown in alphabetical order; since then the
    # order of the list is the order of the lanes, so start from what was shown.
    if data.get("version", 1) < VERSION:
        data["groups"].sort(key=lambda g: g["name"].casefold())
        data["version"] = VERSION
    return data


def set_members(data: Registry, group_id: str, account_ids: object) -> None:
    """Make the group contain exactly these accounts."""
    wanted = set(id_list(account_ids, "accounts"))
    for acc in data["accounts"]:
        if acc["id"] in wanted and group_id not in acc["groups"]:
            acc["groups"].append(group_id)
        elif acc["id"] not in wanted and group_id in acc["groups"]:
            acc["groups"].remove(group_id)


def account_title(acc: Account) -> str:
    return acc["service"] + (f" · {acc['label']}" if acc.get("label") else "")
