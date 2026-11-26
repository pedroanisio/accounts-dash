"""Everything the dashboard page shows, in one answer."""
from __future__ import annotations

from ..domain.catalog import BUILTIN_SERVICES, all_services
from ..ports import Browser, HelperLog, RegistryStore
from .icons import SiteIcons


def dashboard_state(store: RegistryStore, browser: Browser, helper_log: HelperLog, icons: SiteIcons) -> dict:
    data = store.read()
    accounts, nicks = data["accounts"], data["identities"]
    helper = helper_log.seen()
    return {
        # helper: True or False once an account was opened in the profile, else None.
        # nick: the short name given to the identity here, or "".
        "profiles": [dict(p, helper=helper.get(p["dir"]), nick=nicks.get(p["dir"], ""))
                     for p in browser.profiles()],
        "accounts": accounts,
        "groups": data["groups"],
        # Services with an id were added in the dashboard and can be edited.
        "services": [{"name": n, "url": u} for n, u, _ in BUILTIN_SERVICES] + data["services"],
        # Hosts whose site icon can be fetched one by one.
        "site_icons": icons.available(all_services(data), accounts),
        "chrome": browser.label,
        "data_file": store.location,
    }
