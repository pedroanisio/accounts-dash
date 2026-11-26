"""Checks on what the person typed or imported. Each returns the cleaned value or raises UserError."""
from __future__ import annotations

import urllib.parse
from typing import Collection, Iterable, Optional

from .catalog import BUILTIN_SERVICES
from .errors import UserError
from .models import Account, Group, Profile, Registry

TAG_LIMIT, MAX_TAGS = 24, 12
NICK_LIMIT = 40
FIELD_LIMITS = {"service": 60, "label": 80, "project": 60, "env": 24,
                "profile": 64, "url": 2000, "via": 2000, "switch_to": 80, "login": 120, "notes": 500}


def is_web_url(url: object) -> bool:
    """Whether this is an http or https address with a host: the only kind of address Chrome is given."""
    if not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:      # “http://[” is not an address at all
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _require_web_url(url: str) -> None:
    if not is_web_url(url):
        raise UserError("URL must start with http:// or https://.")


def id_list(value: object, field: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise UserError(f"{field} must be a list of ids.")
    return value


def count(value: object, default: int = 0) -> int:
    """A counter or timestamp from an import file, or the default when it is not one."""
    return value if type(value) is int and value >= 0 else default


def known_profile(value: object, profiles: Iterable[Profile]) -> str:
    """The Chrome profile folder that was named, when Chrome reports one by that name."""
    if not isinstance(value, str) or value not in {p["dir"] for p in profiles}:
        raise UserError("Unknown Chrome profile.")
    return value


def clean_account(raw: object, profiles: Iterable[Profile], group_ids: Collection[str] = ()) -> Account:
    if not isinstance(raw, dict):
        raise UserError("Expected an account object.")
    acc: Account = {}
    for field, limit in FIELD_LIMITS.items():
        value = raw.get(field, "")
        if not isinstance(value, str):
            raise UserError(f"{field} must be text.")
        value = value.strip()
        if len(value) > limit:
            raise UserError(f"{field} is longer than {limit} characters.")
        acc[field] = value  # type: ignore[literal-required]
    acc["env"] = acc["env"].lower()
    acc["switch_to"] = " ".join(acc["switch_to"].split())      # one line: it is written to the log
    if not acc["service"]:
        raise UserError("Service is required.")
    if acc["profile"] not in {p["dir"] for p in profiles}:
        raise UserError("Pick one of the Chrome profiles as the identity.")
    _require_web_url(acc["url"])
    if acc["via"] and not is_web_url(acc["via"]):
        raise UserError("The address to open through must start with http:// or https://.")
    if "groups" in raw:
        acc["groups"] = [g for g in dict.fromkeys(id_list(raw["groups"], "groups")) if g in group_ids]
    if "tags" in raw:
        acc["tags"] = clean_tags(raw["tags"])
    return acc


def clean_tag(value: object) -> str:
    """Tags are lower case, so “Billing” and “billing” are the same tag."""
    if not isinstance(value, str):
        raise UserError("A tag must be text.")
    tag = " ".join(value.lower().split())
    if "," in tag:
        raise UserError("A tag cannot contain a comma.")
    if len(tag) > TAG_LIMIT:
        raise UserError(f"The tag “{tag}” is longer than {TAG_LIMIT} characters.")
    return tag


def clean_tags(value: object) -> list[str]:
    if not isinstance(value, list):
        raise UserError("tags must be a list.")
    tags = [t for t in dict.fromkeys(clean_tag(v) for v in value) if t]
    if len(tags) > MAX_TAGS:
        raise UserError(f"An account can have at most {MAX_TAGS} tags.")
    return tags


def clean_service(raw: dict, data: Registry, skip_id: Optional[str] = None) -> tuple[str, str]:
    """The name and start URL of a service the person is adding or editing."""
    name, url = raw.get("name"), raw.get("url")
    if not isinstance(name, str) or not name.strip():
        raise UserError("Give the service a name.")
    if not isinstance(url, str):
        raise UserError("URL must be text.")
    name, url = name.strip(), url.strip()
    if len(name) > FIELD_LIMITS["service"]:
        raise UserError(f"The service name is longer than {FIELD_LIMITS['service']} characters.")
    if len(url) > FIELD_LIMITS["url"]:
        raise UserError(f"The URL is longer than {FIELD_LIMITS['url']} characters.")
    _require_web_url(url)
    if any(n.lower() == name.lower() for n, _url, _hosts in BUILTIN_SERVICES):
        raise UserError(f"“{name}” is already a built-in service.")
    if any(s["name"].lower() == name.lower() and s["id"] != skip_id for s in data["services"]):
        raise UserError(f"There is already a service called “{name}”.")
    return name, url


def clean_group_name(raw: dict, groups: Iterable[Group], skip_id: Optional[str] = None) -> str:
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise UserError("Give the group a name.")
    name = name.strip()
    if len(name) > FIELD_LIMITS["project"]:
        raise UserError(f"The group name is longer than {FIELD_LIMITS['project']} characters.")
    if any(g["name"].lower() == name.lower() and g["id"] != skip_id for g in groups):
        raise UserError(f"There is already a group called “{name}”.")
    return name


def clean_nick(value: object) -> str:
    """A short name for an identity; empty means none."""
    if not isinstance(value, str):
        raise UserError("The short name must be text.")
    value = " ".join(value.split())
    if len(value) > NICK_LIMIT:
        raise UserError(f"The short name is longer than {NICK_LIMIT} characters.")
    return value
