"""Adding, changing, finding and opening accounts."""
from __future__ import annotations

import time
from typing import Callable, Optional, Sequence

from ..domain.errors import NotFound, UserError
from ..domain.hosts import url_host
from ..domain.models import Account, Registry
from ..domain.registry import new_id
from ..domain.validation import clean_account, id_list
from ..ports import Browser, RegistryStore

GONE = "That account is no longer in the registry."

# Given an account and all accounts, returns the address to open instead of the
# account's own, so that a tab already on the site can be reused.
ReuseLink = Callable[[Account, Sequence[Account]], str]


def _find(data: Registry, account_id: str) -> Account:
    acc = next((a for a in data["accounts"] if a["id"] == account_id), None)
    if acc is None:
        raise NotFound(GONE)
    return acc


def add_accounts(store: RegistryStore, browser: Browser, items: Sequence[object]) -> list[Account]:
    """Add all of them, or none when one is not valid."""
    profiles = browser.profiles()
    with store.transaction() as data:
        group_ids = {g["id"] for g in data["groups"]}
        cleaned = [clean_account(item, profiles, group_ids) for item in items]
        for acc in cleaned:
            acc.setdefault("groups", [])
            acc.setdefault("tags", [])
            acc.update(id=new_id(), created=int(time.time()), last_opened=0, open_count=0)
            data["accounts"].append(acc)
    return cleaned


def update_account(store: RegistryStore, browser: Browser, account_id: str, raw: object) -> Account:
    with store.transaction() as data:
        acc = _find(data, account_id)
        acc.update(clean_account(raw, browser.profiles(), {g["id"] for g in data["groups"]}))
        return acc


def delete_account(store: RegistryStore, account_id: str) -> None:
    with store.transaction() as data:
        data["accounts"].remove(_find(data, account_id))


def change_groups(store: RegistryStore, account_id: str, add: object, remove: object) -> Account:
    """Put one account into groups or take it out of them, leaving the rest as it is."""
    add = id_list(add, "add")
    remove = id_list(remove, "remove")
    with store.transaction() as data:
        acc = _find(data, account_id)
        known = {g["id"] for g in data["groups"]}
        if not set(add) <= known:
            raise NotFound("That group no longer exists.")
        keep = [g for g in acc["groups"] if g in known and g not in remove]
        acc["groups"] = keep + [g for g in dict.fromkeys(add) if g not in keep]
        return acc


def open_account(store: RegistryStore, browser: Browser, account_id: str,
                 new_window: bool = False, reuse_link: Optional[ReuseLink] = None) -> Account:
    """Open an account in its profile and note that it was opened."""
    profiles = {p["dir"]: p for p in browser.profiles()}
    with store.transaction() as data:
        acc = next((a for a in data["accounts"] if a["id"] == account_id), None)
        if not acc:
            raise UserError(GONE)
        if acc["profile"] not in profiles:
            raise UserError(f"Chrome profile “{acc['profile']}” no longer exists. "
                            "Edit the account and pick another identity.")
        address = acc["url"]
        if reuse_link and not new_window and url_host(address):
            address = reuse_link(acc, data["accounts"])
        browser.launch(acc["profile"], address, new_window=new_window)
        acc["last_opened"] = int(time.time())
        acc["open_count"] = acc.get("open_count", 0) + 1
        return dict(acc)  # type: ignore[return-value]


def open_profile(browser: Browser, profile: object) -> None:
    if profile not in {p["dir"] for p in browser.profiles()}:
        raise UserError("Unknown Chrome profile.")
    browser.launch(profile)  # type: ignore[arg-type]


def find_accounts(store: RegistryStore, browser: Browser, words: Sequence[str]) -> list[tuple[Account, dict]]:
    """Accounts that have every word somewhere in what describes them, each with its identity."""
    profiles = {p["dir"]: p for p in browser.profiles()}
    data = store.read()
    group_names = {g["id"]: g["name"] for g in data["groups"]}
    nicks = data["identities"]
    tokens = [t.lower() for t in words]
    hits = []
    for acc in data["accounts"]:
        prof = dict(profiles.get(acc["profile"], {}), nick=nicks.get(acc["profile"], ""))
        hay = " ".join([acc["service"], acc["label"], acc["project"], acc["env"], acc["login"],
                        prof.get("email", ""), prof.get("name", ""), prof["nick"],
                        *(group_names.get(g, "") for g in acc["groups"]), *acc["tags"]]).lower()
        if all(t in hay for t in tokens):
            hits.append((acc, prof))
    return hits
