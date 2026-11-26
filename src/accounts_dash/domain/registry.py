"""The registry as a whole: its starting state, its format upgrades, and group membership."""
from __future__ import annotations

import secrets
from typing import Iterable

from .errors import UserError
from .models import Account, Registry
from .validation import FIELD_LIMITS, id_list, is_web_url

VERSION = 2
OPTIONAL_TEXT = ("label", "project", "env", "via", "switch_to", "login", "notes")   # "" when an older version did not write them
COUNTERS = ("created", "last_opened", "open_count")


def new_id() -> str:
    return secrets.token_hex(4)


def new_registry() -> Registry:
    return {"version": VERSION, "accounts": []}


def _need_texts(item: object, fields: Iterable[str], what: str) -> None:
    if not isinstance(item, dict):
        raise UserError(f"{what} is not an object.")
    for field in fields:
        if not isinstance(item.get(field), str):
            raise UserError(f"{what} has no text for “{field}”.")


def _need_web_url(item: dict, what: str) -> None:
    # The file can be edited by hand, so an address in it is checked like one that was typed.
    if not is_web_url(item["url"]):
        raise UserError(f"{what} has an address that does not start with http:// or https://.")


def _is_texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def upgrade(data: Registry) -> Registry:
    """Bring a registry written by an older version up to the current format, in place.

    Everything else relies on the shape this leaves, so a registry that does not
    have it is refused here, with the reason, and is never written back.
    """
    if not isinstance(data, dict) or not isinstance(data.get("accounts"), list):
        raise UserError("It has no list of accounts.")
    if type(data.get("version", 1)) is not int:
        raise UserError("Its version is not a whole number.")
    # Registries written before groups, tags and custom services existed.
    data.setdefault("groups", [])
    data.setdefault("services", [])
    if not isinstance(data["groups"], list) or not isinstance(data["services"], list):
        raise UserError("Its groups and services must be lists.")
    for n, group in enumerate(data["groups"], 1):
        _need_texts(group, ("id", "name"), f"Group {n}")
    for n, service in enumerate(data["services"], 1):
        _need_texts(service, ("id", "name", "url"), f"Service {n}")
        _need_web_url(service, f"Service {n}")
    for n, acc in enumerate(data["accounts"], 1):
        if isinstance(acc, dict):
            for field in OPTIONAL_TEXT:
                acc.setdefault(field, "")
            acc.setdefault("groups", [])
            acc.setdefault("tags", [])
            for field in COUNTERS:
                acc.setdefault(field, 0)
        _need_texts(acc, ("id", *FIELD_LIMITS), f"Account {n}")
        _need_web_url(acc, f"Account {n}")
        if acc["via"] and not is_web_url(acc["via"]):
            raise UserError(f"Account {n} is opened through an address that does not start with http:// or https://.")
        for field in ("groups", "tags"):
            if not _is_texts(acc[field]):
                raise UserError(f"Account {n} has something other than a list of text for “{field}”.")
        for field in COUNTERS:
            if type(acc[field]) is not int:
                raise UserError(f"Account {n} has something other than a whole number for “{field}”.")
    # Short names for identities, by Chrome profile folder.
    if not isinstance(data.get("identities"), dict):
        data["identities"] = {}
    if not all(isinstance(name, str) for name in data["identities"].values()):
        raise UserError("A short name of an identity is not text.")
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
