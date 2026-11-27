"""The command line."""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Sequence

from . import __doc__ as ABOUT
from .app import App, build_app, build_server, harden
from .config import DEFAULT_PORT, base_url
from .domain.errors import UserError
from .domain.models import Account
from .domain.registry import account_title
from .usecases import accounts, transfer
from .usecases.remote_access import RemoteAccess


def server_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(base_url(port) + "/api/ping", timeout=1) as resp:
            return json.load(resp).get("app") == "accounts-dash"
    except (OSError, ValueError):
        return False


def describe(acc: Account, prof: dict) -> str:
    bits = [account_title(acc)]
    if acc["env"]:
        bits.append(f"[{acc['env']}]")
    if acc["project"]:
        bits.append(f"({acc['project']})")
    bits.extend("#" + tag for tag in acc["tags"])
    who = prof.get("email") or acc["profile"]
    bits.append("→ " + (f"{prof['nick']} ({who})" if prof.get("nick") else who))
    return " ".join(bits)


def report_lines(report: dict) -> list[str]:
    acc, grp, svc = report["accounts"], report["groups"], report["services"]
    lines = []
    if report.get("removed"):
        gone = report["removed"]
        lines.append(f"Removed first: {gone['accounts']} accounts, {gone['groups']} groups, "
                     f"{gone['services']} services.")
    lines.append(f"Accounts: {acc['added']} added, {acc['duplicates']} already here, "
                 f"{len(acc['skipped'])} skipped.")
    lines.extend(f"  skipped {item['title']}: {item['reason']}" for item in acc["skipped"])
    lines.append(f"Groups: {grp['added']} added, {grp['existing']} already here.")
    lines.append(f"Services: {svc['added']} added, {svc['existing']} already here.")
    names = report.get("identities") or {}
    if names.get("added") or names.get("existing"):
        lines.append(f"Identity short names: {names['added']} added, {names['existing']} already set here.")
    if report.get("backup"):
        lines.append(f"The registry as it was before is in {report['backup']}")
    return lines


def cmd_serve(app: App, args: argparse.Namespace) -> None:
    tunnel = app.tunnel if args.tunnel else None
    if args.tunnel and tunnel is None:
        sys.exit("This build has no tunnel to use.")
    remote = RemoteAccess() if tunnel else None
    try:
        httpd = build_server(app, args.port, remote)
    except OSError as exc:
        sys.exit(f"Cannot listen on 127.0.0.1:{args.port}: {exc.strerror}. Try --port.")
    app.settings.state_dir.mkdir(parents=True, exist_ok=True)
    pidfile = app.settings.pidfile(args.port)
    pidfile.write_text(str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print(f"accounts-dash on {base_url(args.port)}  (registry: {app.store.location})", flush=True)
    try:
        if tunnel and remote:
            # The server is listening already, so nothing is lost while the tunnel is set up: requests wait.
            remote.publish(tunnel.start(httpd.port))
            print(f"Also on https://{remote.host}, through a Cloudflare tunnel, until this server stops.\n"
                  f"Whoever has this link can use the dashboard, so send it only to yourself:\n"
                  f"  {remote.link}", flush=True)
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if tunnel:
            tunnel.stop()
        pidfile.unlink(missing_ok=True)


def cmd_ui(app: App, args: argparse.Namespace) -> None:
    if not app.browser.available:
        sys.exit("Chrome was not found on this machine.")
    if not server_running(args.port):
        app.settings.state_dir.mkdir(parents=True, exist_ok=True)
        log = open(app.settings.log_file, "a")
        subprocess.Popen([sys.executable, str(app.settings.launcher), "serve", "--port", str(args.port)],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        for _ in range(50):
            if server_running(args.port):
                break
            time.sleep(0.1)
        else:
            sys.exit(f"The server did not start. See {app.settings.log_file}.")
    profiles = app.browser.profiles()
    if not profiles:
        sys.exit("Chrome has no profiles yet.")
    app.browser.launch(profiles[0]["dir"], base_url(args.port) + "/", app=True)
    print(f"Dashboard: {base_url(args.port)}/")


def cmd_stop(app: App, args: argparse.Namespace) -> None:
    pidfile = app.settings.pidfile(args.port)
    try:
        pid = int(pidfile.read_text())
        cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return print("The server is not running.")
    if b"accounts-dash" not in cmdline:
        pidfile.unlink(missing_ok=True)
        return print("The server is not running.")
    os.kill(pid, signal.SIGTERM)
    print("Server stopped.")


def cmd_list(app: App, args: argparse.Namespace) -> None:
    hits = accounts.find_accounts(app.store, app.browser, args.query)
    if not hits:
        print("No accounts match." if args.query else "The registry is empty. Run: accounts-dash ui")
    for acc, prof in hits:
        print(describe(acc, prof))


def cmd_open(app: App, args: argparse.Namespace) -> None:
    hits = accounts.find_accounts(app.store, app.browser, args.query)
    if not hits:
        sys.exit("No accounts match.")
    if len(hits) > 1:
        # Never guess between accounts: one of them may be production.
        print("More than one account matches; add a word to narrow it down:", file=sys.stderr)
        for acc, prof in hits:
            print("  " + describe(acc, prof), file=sys.stderr)
        sys.exit(1)
    acc, prof = hits[0]
    if args.new_window or not server_running(args.port):
        accounts.open_account(app.store, app.browser, acc["id"], new_window=args.new_window)
    else:
        # The running server opens it, so that an open tab can be reused.
        request = urllib.request.Request(
            f"{base_url(args.port)}/api/open/{acc['id']}", data=b"{}", method="POST",
            headers={"X-Accounts-Dash": "1", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(request, timeout=10).close()
        except urllib.error.HTTPError as exc:
            try:
                raise UserError(json.load(exc)["error"])
            except (ValueError, KeyError, TypeError):
                raise UserError(f"The server answered {exc.code}.")
    print("Opened " + describe(acc, prof))


def cmd_helper(app: App, args: argparse.Namespace) -> None:
    if not app.browser.available:
        sys.exit("Chrome was not found on this machine.")
    folder = app.browser.extension_folder(app.settings.extension_dir)
    seen = app.helper_log.seen()
    print(f"""The tab helper is in:
  {folder}

Install it once in each Chrome profile that should reuse open tabs:
  1. Open chrome://extensions in that profile.
  2. Turn on "Developer mode" (top right).
  3. Click "Load unpacked", press Ctrl+L, paste the folder above and choose it.

After an update, reload it there. To let it switch accounts on Instagram, click its
icon in Chrome's toolbar and allow it on www.instagram.com.

Profiles:""")
    for prof in app.browser.profiles():
        status = {True: "helper installed", False: "no helper (opens a new tab each time)",
                  None: "not known yet (open an account in it once)"}[seen.get(prof["dir"])]
        print(f"  {prof['email'] or prof['name']}: {status}")


def cmd_export(app: App, args: argparse.Namespace) -> None:
    export = transfer.export_data(app.store, app.browser)
    text = transfer.export_text(export)
    if not args.file or args.file == "-":
        sys.stdout.write(text)
        return
    try:
        Path(args.file).write_text(text)  # private umask: readable by you only
    except OSError as exc:
        sys.exit(f"Cannot write {args.file}: {exc.strerror}.")
    print(f"Exported {len(export['accounts'])} accounts, {len(export['groups'])} groups and "
          f"{len(export['services'])} services to {args.file}")


def cmd_import(app: App, args: argparse.Namespace) -> None:
    try:
        raw = Path(args.file).read_bytes()
    except OSError as exc:
        sys.exit(f"Cannot read {args.file}: {exc.strerror}.")
    if len(raw) > transfer.IMPORT_BYTES:
        sys.exit(f"{args.file} is larger than {transfer.IMPORT_BYTES // 1_000_000} MB.")
    try:
        incoming = json.loads(raw)
    except ValueError as exc:
        sys.exit(f"{args.file} is not valid JSON: {exc}")
    report = transfer.import_data(app.store, app.browser, incoming, replace=args.replace, dry_run=args.dry_run)
    if args.dry_run:
        print("Nothing was changed. This is what the import would do:")
    print("\n".join(report_lines(report)))


COMMANDS = {"ui": cmd_ui, "serve": cmd_serve, "stop": cmd_stop, "list": cmd_list, "open": cmd_open,
            "helper": cmd_helper, "export": cmd_export, "import": cmd_import, None: cmd_ui}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="accounts-dash", description=(ABOUT or "").split("\n\n")[0])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("ui", help="start the server if needed and open the dashboard (default)")
    p_serve = sub.add_parser("serve", help="run the server in the foreground")
    p_serve.add_argument("--tunnel", action="store_true",
                         help="also give the dashboard a public https address, through a Cloudflare tunnel "
                              "(needs cloudflared), and print the link that signs a browser in")
    sub.add_parser("stop", help="stop the background server")
    p_list = sub.add_parser("list", help="list accounts, optionally filtered by words")
    p_list.add_argument("query", nargs="*")
    p_open = sub.add_parser("open", help="open the one account matching all the words")
    p_open.add_argument("query", nargs="+")
    p_open.add_argument("-w", "--new-window", action="store_true")
    sub.add_parser("helper", help="set up the Chrome extension that reuses open tabs")
    p_export = sub.add_parser("export", help="write accounts, groups and services to a file (default: standard output)")
    p_export.add_argument("file", nargs="?")
    p_import = sub.add_parser("import", help="add the contents of an export file to the registry")
    p_import.add_argument("file")
    p_import.add_argument("--replace", action="store_true",
                          help="remove what is in the registry first (a copy is kept)")
    p_import.add_argument("--dry-run", action="store_true", help="only report what would happen")
    for p in sub.choices.values():
        p.add_argument("--port", type=int, default=argparse.SUPPRESS)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    app = build_app()
    try:
        harden(app.settings)
        COMMANDS[args.command](app, args)
    except UserError as exc:
        sys.exit(str(exc))
