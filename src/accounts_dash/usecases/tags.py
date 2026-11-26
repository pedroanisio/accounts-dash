"""Renaming and removing a tag on every account that has it."""
from __future__ import annotations

from ..domain.errors import UserError
from ..domain.validation import clean_tag
from ..ports import RegistryStore


def rename_tag(store: RegistryStore, old: object, new: object) -> tuple[str, int]:
    """Returns the new tag and how many accounts had the old one. Renaming to a
    tag that exists merges the two."""
    old, new = clean_tag(old), clean_tag(new)
    if not new:
        raise UserError("Give the tag a name.")
    with store.transaction() as data:
        changed = 0
        for acc in data["accounts"]:
            if old in acc["tags"]:
                acc["tags"] = list(dict.fromkeys(new if t == old else t for t in acc["tags"]))
                changed += 1
    return new, changed


def remove_tag(store: RegistryStore, name: object) -> int:
    tag = clean_tag(name)
    with store.transaction() as data:
        changed = 0
        for acc in data["accounts"]:
            if tag in acc["tags"]:
                acc["tags"].remove(tag)
                changed += 1
    return changed
