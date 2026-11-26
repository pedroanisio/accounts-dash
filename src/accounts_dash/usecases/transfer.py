"""Export and import of the whole registry."""
from __future__ import annotations

import json
import time
from typing import Optional

from ..domain.errors import UserError
from ..domain.models import Profile, Registry
from ..domain.registry import new_id
from ..domain.validation import FIELD_LIMITS, clean_account, clean_nick, clean_service, count
from ..ports import Browser, RegistryStore

IMPORT_BYTES = 2_000_000   # largest export file accepted
IMPORT_ACCOUNTS = 5000
BACKUP_LABEL = "before-import"


def export_data(store: RegistryStore, browser: Browser) -> dict:
    """The whole registry, with each account's identity email so that another
    machine can match it to its own Chrome profile."""
    emails = {p["dir"]: p["email"] for p in browser.profiles()}
    data = store.read()
    return {
        "app": "accounts-dash", "format": 1, "exported": int(time.time()),
        "accounts": [dict(a, identity=emails.get(a["profile"], "")) for a in data["accounts"]],
        "groups": data["groups"],
        "services": data["services"],
        # Short names, with the email so that another machine can match the profile.
        "identities": [{"profile": d, "identity": emails[d], "name": name}
                       for d, name in data["identities"].items() if d in emails and name],
    }


def export_text(export: dict) -> str:
    """An export as it is written to a file."""
    return json.dumps(export, indent=2, ensure_ascii=False) + "\n"


def import_data(store: RegistryStore, browser: Browser, incoming: object,
                replace: bool = False, dry_run: bool = False) -> dict:
    """Add an export to the registry, or replace the registry with it.

    Accounts are matched to local Chrome profiles by identity email. Anything
    that cannot be imported is skipped and listed in the report. With
    dry_run=True nothing is written and the report says what would happen.
    """
    if not isinstance(incoming, dict) or not isinstance(incoming.get("accounts"), list):
        raise UserError("This is not an accounts-dash export: it has no list of accounts.")
    if not isinstance(incoming.get("groups", []), list) or not isinstance(incoming.get("services", []), list):
        raise UserError("This is not an accounts-dash export: groups and services must be lists.")
    if len(incoming["accounts"]) > IMPORT_ACCOUNTS:
        raise UserError(f"The file has more than {IMPORT_ACCOUNTS} accounts.")

    profiles = browser.profiles()
    report: dict = {"replace": bool(replace), "applied": not dry_run,
                    "accounts": {"added": 0, "duplicates": 0, "skipped": []},
                    "groups": {"added": 0, "existing": 0},
                    "services": {"added": 0, "existing": 0},
                    "identities": {"added": 0, "existing": 0}}
    if dry_run:
        _merge(store.read(), incoming, profiles, replace, report)
    else:
        with store.transaction() as data:
            backup = store.backup(BACKUP_LABEL)
            if backup:
                report["backup"] = backup
            _merge(data, incoming, profiles, replace, report)
    return report


def _merge(data: Registry, incoming: dict, profiles: list[Profile], replace: bool, report: dict) -> None:
    """Change the registry in place and count in the report what was done."""
    in_accounts = incoming["accounts"]
    in_groups, in_services = incoming.get("groups", []), incoming.get("services", [])
    in_identities = incoming.get("identities", [])
    if not isinstance(in_identities, list):
        in_identities = []

    email_of = {p["dir"]: p["email"].lower() for p in profiles}
    dir_of: dict[str, str] = {}
    for prof in profiles:
        if prof["email"]:
            dir_of.setdefault(prof["email"].lower(), prof["dir"])
    now = int(time.time())

    def local_profile(email: object, profile: object) -> Optional[str]:
        """The Chrome profile here for an identity in the file, or None."""
        folder = profile if isinstance(profile, str) else None
        if isinstance(email, str) and email.strip():
            email = email.strip().lower()
            # Same profile folder with the same identity wins; otherwise go by email.
            return folder if folder and email_of.get(folder) == email else dir_of.get(email)
        return folder if folder in email_of else None

    if replace:
        report["removed"] = {k: len(data[k]) for k in ("accounts", "groups", "services")}  # type: ignore
        data["accounts"], data["groups"], data["services"] = [], [], []

    for raw in in_identities[:IMPORT_ACCOUNTS]:
        if not isinstance(raw, dict):
            continue
        target = local_profile(raw.get("identity"), raw.get("profile"))
        try:
            name = clean_nick(raw.get("name"))
        except UserError:
            continue
        if not target or not name:
            continue
        # A short name set here is kept, unless the file replaces what is here.
        if data["identities"].get(target) and (not replace or data["identities"][target] == name):
            report["identities"]["existing"] += 1
        else:
            data["identities"][target] = name
            report["identities"]["added"] += 1

    for raw in in_services:
        try:
            name, url = clean_service(raw if isinstance(raw, dict) else {}, data)
        except UserError:  # already here, built in, or not usable
            report["services"]["existing"] += 1
            continue
        data["services"].append({"id": new_id(), "name": name, "url": url})
        report["services"]["added"] += 1

    group_map = {}  # id in the file -> id here
    for raw in in_groups:
        if not isinstance(raw, dict) or not isinstance(raw.get("id"), str):
            continue
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > FIELD_LIMITS["project"]:
            continue
        name = name.strip()
        group = next((g for g in data["groups"] if g["name"].lower() == name.lower()), None)
        if group:
            report["groups"]["existing"] += 1
        else:
            group = {"id": new_id(), "name": name}
            data["groups"].append(group)
            report["groups"]["added"] += 1
        group_map[raw["id"]] = group["id"]

    def key_of(acc: dict) -> tuple:
        return acc["service"].lower(), acc["label"].lower(), acc["profile"], acc["url"]

    have = {key_of(a) for a in data["accounts"]}  # type: ignore[arg-type]
    group_ids = {g["id"] for g in data["groups"]}
    skipped = report["accounts"]["skipped"]
    for raw in in_accounts:
        if not isinstance(raw, dict):
            skipped.append({"title": "?", "reason": "Not an account."})
            continue
        title = " · ".join(str(raw.get(k)) for k in ("service", "label") if raw.get(k))[:120] or "?"
        email, profile = raw.get("identity"), raw.get("profile")
        target = local_profile(email, profile)
        if not target:
            if isinstance(email, str) and email.strip():
                reason = f"No Chrome profile here is signed in as {email.strip().lower()}."
            else:
                reason = "Its Chrome profile does not exist here."
            skipped.append({"title": title, "reason": reason})
            continue
        groups = raw.get("groups") if isinstance(raw.get("groups"), list) else []
        try:
            acc = clean_account({
                **{field: raw.get(field, "") for field in FIELD_LIMITS},
                "profile": target,
                "groups": [group_map[g] for g in groups if isinstance(g, str) and g in group_map],
                "tags": raw.get("tags", []),
            }, profiles, group_ids)
        except UserError as exc:
            skipped.append({"title": title, "reason": str(exc)})
            continue
        if key_of(acc) in have:  # type: ignore[arg-type]
            report["accounts"]["duplicates"] += 1
            continue
        have.add(key_of(acc))  # type: ignore[arg-type]
        acc.update(id=new_id(), created=count(raw.get("created"), now),
                   last_opened=count(raw.get("last_opened")), open_count=count(raw.get("open_count")))
        data["accounts"].append(acc)
        report["accounts"]["added"] += 1
