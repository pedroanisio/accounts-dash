"""The route table. Each function takes what it needs out of the request, calls
one use case and returns what to answer. Errors are raised, not answered here:
the transport turns UserError into 400, NotFound into 404 and Conflict into 409."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

from ..domain.errors import NotFound
from ..domain.models import Account
from ..ports import Browser, HelperLog, HistoryReader, RegistryStore
from ..usecases import accounts, discovery, groups, identities, services, state, tags, transfer
from ..usecases.icons import SiteIcons
from ..usecases.remote_access import RemoteAccess
from ..usecases.tab_reuse import TabReuse
from .router import BODY_LIMIT, Request, Response, Router

GO_PATH = "/accounts-dash/go/"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/icons.js": ("icons.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/enter": ("enter.html", "text/html; charset=utf-8"),
    "/enter.js": ("enter.js", "text/javascript; charset=utf-8"),
    "/enter.css": ("enter.css", "text/css; charset=utf-8"),
}

# What follows is about requests that come through a tunnel (see usecases.remote_access).
SESSION_COOKIE = "__Host-accounts-dash"     # “__Host-”: a browser keeps it only from https, and for this host alone
# Answered before sign-in: the sign-in page, what it loads, and the request it makes.
OPEN_TO_ALL = {("GET", "/enter"), ("GET", "/enter.js"), ("GET", "/enter.css"), ("GET", "/icon.svg"),
               ("POST", "/api/enter")}
# Never answered through a tunnel: the tab helper's addresses, which only Chrome on this computer asks.
LOCAL_ONLY = (GO_PATH, "/api/go/", "/api/go-outcome/")
EXPIRED_PAGE = (b"<!doctype html><meta charset=utf-8><title>Accounts</title>"
                b"<p>This link has expired. Open the account from the dashboard again.")


@dataclass(frozen=True)
class Context:
    """What the handlers work with."""
    store: RegistryStore
    browser: Browser
    history: HistoryReader
    icons: SiteIcons
    helper_log: HelperLog
    tabs: TabReuse
    web_dir: Path
    base_url: str
    remote: Optional[RemoteAccess] = None       # set when a tunnel publishes the dashboard

    def reuse_link(self, acc: Account, all_accounts: Sequence[Account]) -> str:
        """The address that opens an account so that an open tab can be reused."""
        return f"{self.base_url}{GO_PATH}{acc['id']}?t={self.tabs.issue(acc, all_accounts)}"


router = Router()
route = router.add


# ── The page ──────────────────────────────────────────────────────────────

def _static(name: str, ctype: str):
    def serve(ctx: Context, req: Request) -> Response:
        return Response(200, (ctx.web_dir / name).read_bytes(), ctype)
    return serve


for _path, (_name, _ctype) in STATIC.items():   # only these files; the path never names one
    route("GET", _path)(_static(_name, _ctype))


@route("GET", "/js/*")
def page_module(ctx: Context, req: Request) -> Response:
    """One of the modules app.js is made of. The name asked for is looked up among the files
    that are in web/js; it is never made into a path, so it cannot name a file anywhere else."""
    name = req.params["rest"]
    folder = ctx.web_dir / "js"
    if name.endswith(".js") and folder.is_dir():
        for entry in folder.iterdir():
            if entry.name == name and entry.is_file():
                return Response(200, entry.read_bytes(), "text/javascript; charset=utf-8")
    raise NotFound("Not found.")


@route("GET", "/api/ping")
def ping(ctx: Context, req: Request):
    return {"app": "accounts-dash"}


@route("POST", "/api/enter", body=1024)
def enter(ctx: Context, req: Request) -> Response:
    """The sign-in page gives the key the server printed and gets a session, which the browser keeps
    out of the reach of the page's scripts and sends back only over https, and only to this site."""
    if ctx.remote is None:
        raise NotFound("Not found.")
    session = ctx.remote.enter(req.body.get("key"))
    return Response(200, {}, headers=[("Set-Cookie", f"{SESSION_COOKIE}={session}; Path=/; Secure; HttpOnly; SameSite=Strict")])


@route("GET", "/api/state")
def get_state(ctx: Context, req: Request):
    return state.dashboard_state(ctx.store, ctx.browser, ctx.helper_log, ctx.icons)


@route("GET", "/api/icon/*")
def get_icon(ctx: Context, req: Request):
    return Response(200, ctx.icons.picture(req.params["rest"]), "image/png", cache="private, max-age=86400")


# ── Reusing an open tab ───────────────────────────────────────────────────

@route("GET", GO_PATH + "*")
def go(ctx: Context, req: Request):
    try:
        forward = ctx.tabs.arrive(req.params["rest"], req.query.get("t"), req.helper)
    except NotFound:
        return Response(404, EXPIRED_PAGE, "text/html; charset=utf-8")
    if forward is None:
        return Response(204)        # the tab stays empty for the helper
    return Response(302, b"", "text/plain", [("Location", forward)])


@route("GET", "/api/go/*")
def go_claim(ctx: Context, req: Request):
    version = req.query.get("v", "")
    ticket = ctx.tabs.claim(req.params["rest"], req.query.get("t"), req.helper,
                            version=int(version) if version.isascii() and version.isdigit() and len(version) < 4 else 1)
    return {"app": "accounts-dash", "url": ticket.url, "start": ticket.start, "strict": ticket.strict,
            "switch_to": ticket.switch_to}


# The helper's requests come from the extension, not from the dashboard's page, so they
# cannot pass the check on where a change comes from. This one changes nothing but the
# log, and like the one above it needs the helper's mark and the ticket.
@route("GET", "/api/go-outcome/*")
def go_outcome(ctx: Context, req: Request):
    ctx.tabs.report(req.params["rest"], req.query.get("t"), req.helper, req.query.get("outcome"))
    return {}


# ── Export and import ─────────────────────────────────────────────────────

@route("GET", "/api/export")
def export(ctx: Context, req: Request):
    name = time.strftime("accounts-dash-%Y-%m-%d.json")
    text = transfer.export_text(transfer.export_data(ctx.store, ctx.browser))
    return Response(200, text.encode(), "application/json; charset=utf-8",
                    [("Content-Disposition", f'attachment; filename="{name}"')])


@route("POST", "/api/import", body=transfer.IMPORT_BYTES)
def import_(ctx: Context, req: Request):
    return {"report": transfer.import_data(
        ctx.store, ctx.browser, req.body.get("data"),
        replace=req.body.get("replace") is True, dry_run=req.body.get("dry_run") is True)}


# ── Accounts ──────────────────────────────────────────────────────────────

@route("POST", "/api/accounts", body=BODY_LIMIT, status=201)
def add_accounts(ctx: Context, req: Request):
    listed = req.body.get("accounts")
    items = listed if isinstance(listed, list) else [req.body]
    return {"accounts": accounts.add_accounts(ctx.store, ctx.browser, items)}


@route("PUT", "/api/accounts/{id}", body=BODY_LIMIT)
def update_account(ctx: Context, req: Request):
    return {"account": accounts.update_account(ctx.store, ctx.browser, req.params["id"], req.body)}


@route("DELETE", "/api/accounts/{id}")
def delete_account(ctx: Context, req: Request):
    accounts.delete_account(ctx.store, req.params["id"])
    return {"ok": True}


@route("POST", "/api/accounts/{id}/groups", body=BODY_LIMIT)
def change_account_groups(ctx: Context, req: Request):
    return {"account": accounts.change_groups(
        ctx.store, req.params["id"], req.body.get("add", []), req.body.get("remove", []))}


@route("POST", "/api/open/{id}", body=BODY_LIMIT)
def open_account(ctx: Context, req: Request):
    return {"account": accounts.open_account(
        ctx.store, ctx.browser, req.params["id"],
        new_window=bool(req.body.get("new_window")), reuse_link=ctx.reuse_link)}


@route("POST", "/api/open-profile", body=BODY_LIMIT)
def open_profile(ctx: Context, req: Request):
    accounts.open_profile(ctx.browser, req.body.get("profile"))
    return {"ok": True}


@route("POST", "/api/discover")
def discover(ctx: Context, req: Request):
    return discovery.discover(ctx.store, ctx.browser, ctx.history)


# ── Groups ────────────────────────────────────────────────────────────────

@route("POST", "/api/groups", body=BODY_LIMIT, status=201)
def create_group(ctx: Context, req: Request):
    return {"group": groups.create_group(ctx.store, req.body)}


@route("POST", "/api/groups/order", body=BODY_LIMIT)
def order_groups(ctx: Context, req: Request):
    return {"groups": groups.order_groups(ctx.store, req.body.get("ids"))}


@route("PUT", "/api/groups/{id}", body=BODY_LIMIT)
def update_group(ctx: Context, req: Request):
    return {"group": groups.update_group(ctx.store, req.params["id"], req.body)}


@route("DELETE", "/api/groups/{id}")
def delete_group(ctx: Context, req: Request):
    groups.delete_group(ctx.store, req.params["id"])
    return {"ok": True}


# ── Identities, services, tags ────────────────────────────────────────────

@route("POST", "/api/identity", body=BODY_LIMIT)
def set_identity_name(ctx: Context, req: Request):
    profile = req.body.get("profile")
    return {"profile": profile,
            "name": identities.set_short_name(ctx.store, ctx.browser, profile, req.body.get("name"))}


@route("POST", "/api/services", body=BODY_LIMIT, status=201)
def add_service(ctx: Context, req: Request):
    return {"service": services.add_service(ctx.store, req.body)}


@route("PUT", "/api/services/{id}", body=BODY_LIMIT)
def update_service(ctx: Context, req: Request):
    return {"service": services.update_service(ctx.store, req.params["id"], req.body)}


@route("DELETE", "/api/services/{id}")
def delete_service(ctx: Context, req: Request):
    services.delete_service(ctx.store, req.params["id"])
    return {"ok": True}


@route("POST", "/api/tags/rename", body=BODY_LIMIT)
def rename_tag(ctx: Context, req: Request):
    tag, changed = tags.rename_tag(ctx.store, req.body.get("from"), req.body.get("to"))
    return {"tag": tag, "accounts": changed}


@route("POST", "/api/tags/remove", body=BODY_LIMIT)
def remove_tag(ctx: Context, req: Request):
    return {"ok": True, "accounts": tags.remove_tag(ctx.store, req.body.get("name"))}
