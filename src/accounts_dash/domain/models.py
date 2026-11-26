"""The shape of the data.

These are plain dictionaries, described with TypedDict: the registry file and the
dashboard's API are exactly these dictionaries, so nothing is converted on the way
in or out and a field this version does not know about survives a save.
"""
from __future__ import annotations

from typing import TypedDict


class Profile(TypedDict):
    """A Chrome profile and the Google identity signed in to it."""
    dir: str
    name: str
    email: str
    domain: str
    managed: bool


class Group(TypedDict):
    id: str
    name: str


class Service(TypedDict):
    """A service the person added in the dashboard."""
    id: str
    name: str
    url: str


class Account(TypedDict, total=False):
    id: str
    service: str
    label: str
    project: str
    env: str
    profile: str
    url: str
    via: str        # opened in place of url when no tab is reused; "" for none
    switch_to: str  # the account's name in the site's own list of accounts, for the tab helper to pick; "" for none
    login: str
    notes: str
    groups: list[str]
    tags: list[str]
    created: int
    last_opened: int
    open_count: int


class Registry(TypedDict, total=False):
    version: int
    accounts: list[Account]
    groups: list[Group]
    services: list[Service]
    identities: dict[str, str]      # Chrome profile folder -> short name


# A service as the matching code sees it: (name, start URL, hosts).
# A host starting with "." matches any subdomain, and a host may be followed by
# the start of a path (see domain.matching.ServiceIndex).
ServiceEntry = tuple[str, str, list[str]]
