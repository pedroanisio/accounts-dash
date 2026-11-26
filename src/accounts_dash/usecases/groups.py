"""Groups: named sets of accounts, shown as lanes in the order of the list."""
from __future__ import annotations

from ..domain.errors import NotFound
from ..domain.models import Group, Registry
from ..domain.registry import new_id, set_members
from ..domain.validation import clean_group_name, id_list
from ..ports import RegistryStore


def _find(data: Registry, group_id: str) -> Group:
    group = next((g for g in data["groups"] if g["id"] == group_id), None)
    if group is None:
        raise NotFound("That group no longer exists.")
    return group


def create_group(store: RegistryStore, raw: dict) -> Group:
    with store.transaction() as data:
        group: Group = {"id": new_id(), "name": clean_group_name(raw, data["groups"])}
        if "accounts" in raw:
            set_members(data, group["id"], raw["accounts"])
        data["groups"].append(group)
    return group


def update_group(store: RegistryStore, group_id: str, raw: dict) -> Group:
    with store.transaction() as data:
        group = _find(data, group_id)
        if "name" in raw:
            group["name"] = clean_group_name(raw, data["groups"], skip_id=group["id"])
        if "accounts" in raw:
            set_members(data, group["id"], raw["accounts"])
        return group


def delete_group(store: RegistryStore, group_id: str) -> None:
    with store.transaction() as data:
        group = _find(data, group_id)
        set_members(data, group["id"], [])
        data["groups"].remove(group)


def order_groups(store: RegistryStore, ids: object) -> list[Group]:
    wanted = id_list(ids, "ids")
    with store.transaction() as data:
        # Groups that are not named keep their order, after the named ones.
        rank = {gid: i for i, gid in enumerate(dict.fromkeys(wanted))}
        data["groups"].sort(key=lambda g: rank.get(g["id"], len(rank)))
        return data["groups"]
