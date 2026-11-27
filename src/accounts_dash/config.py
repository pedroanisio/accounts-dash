"""Where things are. Read once from the environment; nothing else looks at it."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

APP = "accounts-dash"
DEFAULT_PORT = 8377


def base_url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


@dataclass(frozen=True)
class Settings:
    home: Path
    root: Path                  # the project folder: launcher, web/ and extension/
    config_dir: Path
    state_dir: Path
    data_file: Path
    icon_dir: Path
    dry_run: bool               # print the browser command instead of running it
    chrome_command: Optional[str]
    chrome_dir: Optional[str]
    tunnel_command: Optional[str] = None    # the cloudflared to run, when it is not the one on the PATH

    @property
    def web_dir(self) -> Path:
        return self.root / "web"

    @property
    def extension_dir(self) -> Path:
        return self.root / "extension"

    @property
    def launcher(self) -> Path:
        return self.root / APP

    @property
    def helper_file(self) -> Path:
        return self.state_dir / "helper.json"

    @property
    def log_file(self) -> Path:
        return self.state_dir / "server.log"

    def pidfile(self, port: int) -> Path:
        return self.state_dir / f"server-{port}.pid"


def load_settings(environ: Optional[Mapping[str, str]] = None, home: Optional[Path] = None) -> Settings:
    env = os.environ if environ is None else environ
    home = home or Path.home()
    config_dir = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / APP
    return Settings(
        home=home,
        root=Path(__file__).resolve().parents[2],
        config_dir=config_dir,
        state_dir=Path(env.get("XDG_STATE_HOME") or home / ".local/state") / APP,
        data_file=Path(env.get("ACCOUNTS_DASH_DATA") or config_dir / "accounts.json"),
        icon_dir=Path(env.get("XDG_CACHE_HOME") or home / ".cache") / APP / "icons",
        dry_run=env.get("ACCOUNTS_DASH_DRY_RUN") == "1",
        chrome_command=env.get("ACCOUNTS_DASH_CHROME") or None,
        chrome_dir=env.get("ACCOUNTS_DASH_CHROME_DIR") or None,
        tunnel_command=env.get("ACCOUNTS_DASH_CLOUDFLARED") or None,
    )
