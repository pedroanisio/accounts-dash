"""Chrome (or Chromium): where it is, its profiles, and how to start it."""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..config import Settings
from ..domain.errors import UserError
from ..domain.models import Profile


@dataclass(frozen=True)
class ChromeInstall:
    command: list[str]      # what to run, before the arguments
    data_dir: Path          # Chrome's user data folder, one subfolder per profile
    label: str
    sandboxed: bool = False     # it cannot read this project's folder

    def profile_file(self, profile: str, name: str) -> Path:
        return self.data_dir / profile / name


def detect_chrome(settings: Settings) -> Optional[ChromeInstall]:
    if settings.chrome_command and settings.chrome_dir:
        command = shlex.split(settings.chrome_command)
        return ChromeInstall(command, Path(settings.chrome_dir), "custom",
                             sandboxed=Path(command[0]).name == "flatpak")
    home = settings.home
    flatpak = shutil.which("flatpak")
    fp_dir = home / ".var/app/com.google.Chrome/config/google-chrome"
    if flatpak and fp_dir.is_dir():
        return ChromeInstall([flatpak, "run", "--command=/app/bin/chrome", "com.google.Chrome"],
                             fp_dir, "Google Chrome (Flatpak)", sandboxed=True)
    for exe, rel, label in [
        ("google-chrome-stable", ".config/google-chrome", "Google Chrome"),
        ("google-chrome", ".config/google-chrome", "Google Chrome"),
        ("chromium-browser", ".config/chromium", "Chromium"),
        ("chromium", ".config/chromium", "Chromium"),
    ]:
        path = shutil.which(exe)
        if path and (home / rel).is_dir():
            return ChromeInstall([path], home / rel, label)
    return None


class Chrome:
    def __init__(self, install: Optional[ChromeInstall], user_umask: int, dry_run: bool = False) -> None:
        self.install = install
        self._user_umask = user_umask
        self._dry_run = dry_run

    @property
    def available(self) -> bool:
        return self.install is not None

    @property
    def label(self) -> Optional[str]:
        return self.install.label if self.install else None

    def profiles(self) -> list[Profile]:
        """Chrome's own list of profiles and the Google identity signed in to each."""
        if not self.install:
            return []
        try:
            local_state = json.loads((self.install.data_dir / "Local State").read_text())
        except (OSError, ValueError):
            return []
        prof = local_state.get("profile", {})
        cache = prof.get("info_cache", {})
        order = [d for d in prof.get("profiles_order", []) if d in cache]
        order += [d for d in cache if d not in order]
        out: list[Profile] = []
        for d in order:
            info = cache[d]
            domain = info.get("hosted_domain") or ""
            out.append({
                "dir": d,
                "name": info.get("name") or d,
                "email": info.get("user_name") or "",
                "domain": "" if domain == "NO_HOSTED_DOMAIN" else domain,
                "managed": bool(info.get("is_managed")),
            })
        return out

    def launch(self, profile: str, url: Optional[str] = None,
               new_window: bool = False, app: bool = False) -> None:
        if not self.install:
            raise UserError("Chrome was not found on this machine.")
        argv = list(self.install.command) + [f"--profile-directory={profile}"]
        if new_window:
            argv.append("--new-window")
        if url:
            argv.append(f"--app={url}" if app else url)
        if self._dry_run:
            print("DRY RUN:", shlex.join(argv), flush=True)
            return
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True,
                                umask=self._user_umask)  # Chrome keeps the normal umask
        threading.Thread(target=proc.wait, daemon=True).start()

    def extension_folder(self, source: Path) -> Path:
        """The helper extension, in a folder Chrome is able to read."""
        if not self.install or not self.install.sandboxed:
            return source
        # It gets a copy next to its own data, which it is able to read.
        target = self.install.data_dir.parent / "accounts-dash-helper"
        shutil.copytree(source, target, dirs_exist_ok=True)
        return target
