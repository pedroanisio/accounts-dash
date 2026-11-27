"""The one place that knows which real things stand behind the interfaces.

Everything else is handed what it needs. To run the tool against something else
(another browser, a registry kept elsewhere), this is the file to change; the
tests build the same objects with in-memory stand-ins.
"""
from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from typing import Optional

from .adapters.chrome import Chrome, detect_chrome
from .adapters.chrome_favicons import ChromeFavicons
from .adapters.chrome_history import ChromeHistory
from .adapters.helper_file import HelperFile
from .adapters.icon_cache import IconFolder
from .adapters.json_store import JsonStore
from .adapters.tunnel import CloudflareTunnel
from .config import Settings, base_url, load_settings
from .ports import Browser, HelperLog, HistoryReader, RegistryStore, Tunnel
from .server.api import Context
from .server.transport import DashServer
from .usecases.icons import SiteIcons
from .usecases.remote_access import RemoteAccess
from .usecases.tab_reuse import TabReuse


@dataclass(frozen=True)
class App:
    settings: Settings
    store: RegistryStore
    browser: Browser
    history: HistoryReader
    icons: SiteIcons
    helper_log: HelperLog
    tunnel: Optional[Tunnel] = None     # None: this build cannot publish the dashboard


def build_app() -> App:
    settings = load_settings()
    # Everything this tool writes is private to the user: files 0600, directories 0700.
    user_umask = os.umask(0o077)
    install = detect_chrome(settings)
    browser = Chrome(install, user_umask, dry_run=settings.dry_run)
    return App(
        settings=settings,
        store=JsonStore(settings.data_file),
        browser=browser,
        history=ChromeHistory(install),
        icons=SiteIcons(browser, ChromeFavicons(install), IconFolder(settings.icon_dir)),
        helper_log=HelperFile(settings.helper_file),
        tunnel=CloudflareTunnel(settings.tunnel_command, notify=_log),
    )


def harden(settings: Settings) -> None:
    """Tighten directories and files created before the private umask was in place."""
    for folder in (settings.config_dir, settings.state_dir):
        if folder.is_dir():
            folder.chmod(0o700)
            for child in folder.iterdir():
                if child.is_file():
                    child.chmod(0o600)


def _log(message: str) -> None:
    sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))


def build_server(app: App, port: int, remote: Optional[RemoteAccess] = None) -> DashServer:
    """Raises OSError when the port cannot be listened on.

    `remote` is given when a tunnel will publish the server: it decides which of the requests
    that come through the tunnel are answered. Without it, all of them are refused.
    """
    server = DashServer(port)
    server.context = Context(
        store=app.store, browser=app.browser, history=app.history, icons=app.icons,
        helper_log=app.helper_log, tabs=TabReuse(app.browser, app.helper_log, notify=_log),
        web_dir=app.settings.web_dir, base_url=base_url(server.port), remote=remote)
    return server
