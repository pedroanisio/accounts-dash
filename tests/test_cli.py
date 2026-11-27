"""The command line: each command with stand-ins behind it, then the ./accounts-dash file itself.

Every command here is given a port of its own. Without one it would use the default port,
where the real dashboard of whoever runs the tests may be listening.
"""
import contextlib
import io
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from accounts_dash import cli
from accounts_dash.app import App, build_server, harden
from accounts_dash.config import DEFAULT_PORT, base_url, load_settings
from accounts_dash.domain.errors import UserError
from accounts_dash.usecases import accounts, groups, identities, transfer
from accounts_dash.usecases.icons import SiteIcons

from .fakes import (CLOUDFLARED_FAILS, FILLED, TUNNEL_HOST, FakeBrowser, FakeHistory, FakeIconSource, MemoryHelperLog,
                    MemoryIconCache, MemoryStore, account, fake_cloudflared, stored)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(condition, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


class CliCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        settings = load_settings({"XDG_CONFIG_HOME": str(self.dir / "config"), "XDG_STATE_HOME": str(self.dir / "state"),
                                  "XDG_CACHE_HOME": str(self.dir / "cache")}, home=self.dir)
        self.store, self.browser, self.log = MemoryStore(), FakeBrowser(), MemoryHelperLog()
        self.app = App(settings=settings, store=self.store, browser=self.browser, history=FakeHistory(),
                       icons=SiteIcons(self.browser, FakeIconSource(), MemoryIconCache()), helper_log=self.log)
        self.port = free_port()             # nothing listens on it, until serve() is called

    def run_command(self, *argv):
        """Run one command as main() does, on this test's port → (what it exited with, stdout, stderr)."""
        args = cli.build_parser().parse_args(["--port", str(self.port), *argv])
        out, err, code = io.StringIO(), io.StringIO(), None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                cli.COMMANDS[args.command](self.app, args)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def listen(self, server):
        """Answer requests on this server until the test ends, and send the commands to its port."""
        quiet = contextlib.redirect_stderr(io.StringIO())       # the server's log lines
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def serve(self):
        """The real server, with this test's stand-ins behind it."""
        self.listen(build_server(self.app, 0))

    def add(self, **more):
        return accounts.add_accounts(self.store, self.browser, [account(**more)])[0]


class Parser(unittest.TestCase):
    def test_the_port_may_come_before_or_after_the_command(self):
        parse = cli.build_parser().parse_args
        self.assertEqual((parse(["--port", "9", "list"]).port, parse(["list", "--port", "9"]).port), (9, 9))
        self.assertEqual(parse(["list"]).port, DEFAULT_PORT)

    def test_no_command_opens_the_dashboard(self):
        args = cli.build_parser().parse_args([])
        self.assertEqual((args.command, args.port), (None, DEFAULT_PORT))
        self.assertIs(cli.COMMANDS[None], cli.cmd_ui)

    def test_every_command_the_parser_knows_has_code_behind_it(self):
        parser = cli.build_parser()
        known = next(action for action in parser._actions if action.dest == "command").choices
        self.assertEqual(set(known) | {None}, set(cli.COMMANDS))


class WhatIsPrinted(unittest.TestCase):
    def test_an_account_on_one_line(self):
        acc = dict(stored(), **FILLED)
        self.assertEqual(cli.describe(acc, {}), "GitHub → Default")
        acc.update(label="main", env="prod", project="Shop", tags=["billing", "ops"])
        self.assertEqual(cli.describe(acc, {"email": "work@example.com"}),
                         "GitHub · main [prod] (Shop) #billing #ops → work@example.com")
        self.assertEqual(cli.describe(acc, {"email": "work@example.com", "nick": "Work"})[-25:], "→ Work (work@example.com)")

    def test_an_import_report(self):
        report = {"accounts": {"added": 2, "duplicates": 1, "skipped": [{"title": "GitHub", "reason": "Not an account."}]},
                  "groups": {"added": 1, "existing": 0}, "services": {"added": 0, "existing": 3},
                  "identities": {"added": 1, "existing": 2}, "backup": "/x/accounts.before-import.json",
                  "removed": {"accounts": 4, "groups": 1, "services": 0}}
        self.assertEqual(cli.report_lines(report), [
            "Removed first: 4 accounts, 1 groups, 0 services.",
            "Accounts: 2 added, 1 already here, 1 skipped.",
            "  skipped GitHub: Not an account.",
            "Groups: 1 added, 0 already here.",
            "Services: 0 added, 3 already here.",
            "Identity short names: 1 added, 2 already set here.",
            "The registry as it was before is in /x/accounts.before-import.json"])
        plain = {"accounts": {"added": 0, "duplicates": 0, "skipped": []}, "groups": {"added": 0, "existing": 0},
                 "services": {"added": 0, "existing": 0}, "identities": {"added": 0, "existing": 0}}
        self.assertEqual(len(cli.report_lines(plain)), 3)


class Harden(CliCase):
    def test_what_was_made_before_the_private_umask_is_closed_to_others(self):
        config = self.app.settings.config_dir
        (config / "deeper").mkdir(parents=True)
        for path, mode in [(config, 0o755), (config / "accounts.json", 0o644), (config / "deeper", 0o755),
                           (config / "deeper" / "other.txt", 0o644)]:
            path.touch()
            path.chmod(mode)
        harden(self.app.settings)           # the state folder does not exist yet, and that is fine
        modes = [path.stat().st_mode & 0o777 for path in (config, config / "accounts.json", config / "deeper" / "other.txt")]
        self.assertEqual(modes, [0o700, 0o600, 0o644])      # the folder keeps others out of what is deeper
        self.assertFalse(self.app.settings.state_dir.exists())


class ListAndOpen(CliCase):
    def test_list(self):
        self.assertEqual(self.run_command("list"), (None, "The registry is empty. Run: accounts-dash ui\n", ""))
        self.add(label="main", tags=["billing"])
        self.add(service="GitLab", url="https://gitlab.com/", profile="Profile 1")
        self.assertEqual(self.run_command("list", "nothing")[1], "No accounts match.\n")
        self.assertEqual(self.run_command("list", "git", "billing")[1], "GitHub · main #billing → work@example.com\n")
        self.assertEqual(len(self.run_command("list")[1].splitlines()), 2)

    def test_open_never_guesses_between_two_accounts(self):
        self.add(label="main", env="prod")
        self.add(label="test", env="lab")
        code, out, err = self.run_command("open", "github")
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, "More than one account matches; add a word to narrow it down:\n"
                              "  GitHub · main [prod] → work@example.com\n  GitHub · test [lab] → work@example.com\n")
        self.assertEqual(self.browser.launched, [])
        self.assertEqual(self.run_command("open", "nothing"), ("No accounts match.", "", ""))

    def test_open_without_a_server_starts_chrome_itself(self):
        acc = self.add(label="main")
        self.assertEqual(self.run_command("open", "main"), (None, "Opened GitHub · main → work@example.com\n", ""))
        self.assertEqual(self.browser.launched, [("Default", "https://github.com/", False, False)])
        self.assertEqual(self.store.data["accounts"][0]["open_count"], 1)
        self.assertEqual(acc["open_count"], 0)

    def test_open_asks_a_running_server_so_that_an_open_tab_is_reused(self):
        acc = self.add()
        self.serve()
        self.assertEqual(self.run_command("open", "github")[:2], (None, "Opened GitHub → work@example.com\n"))
        profile, link, new_window, _ = self.browser.launched[0]
        self.assertEqual((profile, new_window), ("Default", False))
        self.assertTrue(link.startswith(f"{base_url(self.port)}/accounts-dash/go/{acc['id']}?t="), link)
        # A new window was asked for: there is nothing to reuse, so it does not go through the server.
        self.assertEqual(self.run_command("open", "github", "-w")[0], None)
        self.assertEqual(self.browser.launched[1], ("Default", "https://github.com/", True, False))
        self.assertEqual(self.store.data["accounts"][0]["open_count"], 2)

    def test_what_the_server_refuses_is_said_in_its_words(self):
        self.add()
        self.serve()
        self.browser.available = False
        with self.assertRaisesRegex(UserError, "^Chrome was not found on this machine.$"):
            self.run_command("open", "github")

    def test_an_answer_that_is_not_the_servers_is_reported_by_its_number(self):
        class Proxy(BaseHTTPRequestHandler):                    # says it is accounts-dash, then answers like something else
            def answer(self, status, body):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.answer(200, b'{"app": "accounts-dash"}')

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                self.answer(502, b"<html>Bad gateway</html>")

            def log_message(self, *args):
                pass

        self.add()
        self.listen(HTTPServer(("127.0.0.1", 0), Proxy))
        with self.assertRaisesRegex(UserError, "^The server answered 502.$"):
            self.run_command("open", "github")
        self.assertEqual(self.browser.launched, [])


class Ui(CliCase):
    def test_it_opens_the_dashboard_of_a_server_that_is_already_running(self):
        self.serve()
        with mock.patch.object(subprocess, "Popen") as started:
            self.assertEqual(self.run_command("ui")[:2], (None, f"Dashboard: {base_url(self.port)}/\n"))
        started.assert_not_called()
        self.assertEqual(self.browser.launched, [("Default", f"{base_url(self.port)}/", False, True)])

    def test_without_chrome_or_without_a_profile_it_says_so(self):
        self.browser.available = False
        self.assertEqual(self.run_command("ui")[0], "Chrome was not found on this machine.")
        self.browser.available = True
        self.browser._profiles = []
        self.serve()
        self.assertEqual(self.run_command("ui")[0], "Chrome has no profiles yet.")
        self.assertEqual(self.browser.launched, [])


class Helper(CliCase):
    def test_it_says_where_the_extension_is_and_which_profiles_have_it(self):
        self.log.note("Default", True)
        code, out, _ = self.run_command("helper")
        self.assertIsNone(code)
        self.assertIn(f"The tab helper is in:\n  {self.app.settings.extension_dir}\n", out)
        self.assertTrue(out.endswith("Profiles:\n  work@example.com: helper installed\n"
                                     "  me@example.org: not known yet (open an account in it once)\n"), out)
        self.log.note("Profile 1", False)
        self.assertIn("me@example.org: no helper (opens a new tab each time)", self.run_command("helper")[1])

    def test_without_chrome_it_says_so(self):
        self.browser.available = False
        self.assertEqual(self.run_command("helper"), ("Chrome was not found on this machine.", "", ""))


class ExportAndImport(CliCase):
    def setUp(self):
        super().setUp()
        gid = groups.create_group(self.store, {"name": "Client A"})["id"]
        self.add(groups=[gid], tags=["billing"])
        identities.set_short_name(self.store, self.browser, "Default", "Work")
        self.file = self.dir / "export.json"

    def test_export_to_standard_output(self):
        for argv in (["export"], ["export", "-"]):
            code, out, err = self.run_command(*argv)
            self.assertEqual((code, err), (None, ""))
            export = json.loads(out)
            self.assertEqual((export["app"], export["accounts"][0]["identity"]), ("accounts-dash", "work@example.com"))

    def test_export_to_a_file_and_to_where_no_file_can_be(self):
        code, out, _ = self.run_command("export", str(self.file))
        self.assertEqual((code, out), (None, f"Exported 1 accounts, 1 groups and 0 services to {self.file}\n"))
        self.assertEqual(json.loads(self.file.read_text())["groups"][0]["name"], "Client A")
        nowhere = self.dir / "missing" / "export.json"
        self.assertEqual(self.run_command("export", str(nowhere))[0], f"Cannot write {nowhere}: No such file or directory.")

    def test_import_of_what_was_exported_into_an_empty_registry(self):
        self.run_command("export", str(self.file))
        before, self.app = self.store, App(**{**vars(self.app), "store": MemoryStore()})
        code, out, _ = self.run_command("import", str(self.file), "--dry-run")
        self.assertEqual((code, out), (None, "Nothing was changed. This is what the import would do:\n"
                                             "Accounts: 1 added, 0 already here, 0 skipped.\n"
                                             "Groups: 1 added, 0 already here.\nServices: 0 added, 0 already here.\n"
                                             "Identity short names: 1 added, 0 already set here.\n"))
        self.assertEqual((self.app.store.data["accounts"], self.app.store.saves), ([], 0))
        code, out, _ = self.run_command("import", str(self.file))
        self.assertEqual((code, out.splitlines()[0], out.splitlines()[-1]),
                         (None, "Accounts: 1 added, 0 already here, 0 skipped.",
                          "The registry as it was before is in memory.before-import"))
        there = self.app.store.data
        self.assertEqual((there["accounts"][0]["tags"], there["identities"]), (["billing"], {"Default": "Work"}))
        self.assertEqual(there["accounts"][0]["groups"], [there["groups"][0]["id"]])
        self.assertEqual(len(before.data["accounts"]), 1)

    def test_import_with_replace_says_what_it_removed(self):
        self.file.write_text(json.dumps({"accounts": [account(service="Solo", identity="work@example.com")]}))
        out = self.run_command("import", str(self.file), "--replace")[1]
        self.assertEqual(out.splitlines()[0], "Removed first: 1 accounts, 1 groups, 0 services.")
        self.assertEqual([a["service"] for a in self.store.data["accounts"]], ["Solo"])

    def test_files_that_cannot_be_imported(self):
        missing = self.dir / "missing.json"
        self.assertEqual(self.run_command("import", str(missing))[0], f"Cannot read {missing}: No such file or directory.")
        self.file.write_text("{ not json")
        self.assertTrue(self.run_command("import", str(self.file))[0].startswith(f"{self.file} is not valid JSON: "))
        self.file.write_bytes(b" " * (transfer.IMPORT_BYTES + 1))
        self.assertEqual(self.run_command("import", str(self.file))[0], f"{self.file} is larger than 2 MB.")
        self.file.write_text("[]")
        with self.assertRaisesRegex(UserError, "no list of accounts"):      # main() ends the command with these words
            self.run_command("import", str(self.file))
        self.assertEqual((len(self.store.data["accounts"]), self.store.backups), (1, []))


class Main(CliCase):
    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "build_app", return_value=self.app), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                cli.main(["--port", str(self.port), *argv])
            except SystemExit as stop:
                return stop.code, out.getvalue()
        return None, out.getvalue()

    def test_what_the_user_got_wrong_ends_the_command_with_the_reason_and_no_traceback(self):
        export = self.dir / "export.json"
        export.write_text("[]")
        code, out = self.main("import", str(export))
        self.assertEqual((code, out), ("This is not an accounts-dash export: it has no list of accounts.", ""))

    def test_it_closes_the_folders_before_it_runs_the_command(self):
        config = self.app.settings.config_dir
        config.mkdir(parents=True)
        config.chmod(0o755)
        self.assertEqual(self.main("list"), (None, "The registry is empty. Run: accounts-dash ui\n"))
        self.assertEqual(config.stat().st_mode & 0o777, 0o700)


class ServeAndStop(CliCase):
    def pidfile(self):
        state = self.app.settings.state_dir
        state.mkdir(parents=True, exist_ok=True)
        return self.app.settings.pidfile(self.port)

    def process(self, *argv):
        """A process that waits, with these words after its command."""
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *argv])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        return proc

    def test_serve_on_a_port_that_is_taken(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            self.port = taken.getsockname()[1]
            code, out, _ = self.run_command("serve")
        self.assertEqual((code, out), (f"Cannot listen on 127.0.0.1:{self.port}: Address already in use. Try --port.", ""))
        self.assertFalse(self.app.settings.pidfile(self.port).exists())

    def test_stop_when_nothing_was_started(self):
        self.assertEqual(self.run_command("stop"), (None, "The server is not running.\n", ""))
        self.pidfile().write_text("not a number")
        self.assertEqual(self.run_command("stop")[1], "The server is not running.\n")

    def test_stop_when_the_server_is_gone_and_its_number_too(self):
        gone = subprocess.Popen([sys.executable, "-c", ""])
        gone.wait()
        self.pidfile().write_text(str(gone.pid))
        self.assertEqual(self.run_command("stop")[1], "The server is not running.\n")

    def test_stop_never_ends_a_process_that_is_not_this_tool(self):
        # The server is gone and its number was given to another program.
        other = self.process()
        self.pidfile().write_text(str(other.pid))
        self.assertEqual(self.run_command("stop")[1], "The server is not running.\n")
        self.assertFalse(self.pidfile().exists())
        time.sleep(0.1)
        self.assertIsNone(other.poll())                     # still running

    def test_stop_ends_the_process_in_the_pid_file(self):
        server = self.process("accounts-dash", "serve")
        self.pidfile().write_text(str(server.pid))
        self.assertEqual(self.run_command("stop")[1], "Server stopped.\n")
        self.assertEqual(server.wait(timeout=10), -signal.SIGTERM)


class Launcher(unittest.TestCase):
    """The ./accounts-dash file itself, in a home folder of its own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        chrome = self.dir / "chrome"
        chrome.mkdir()
        (chrome / "Local State").write_text(json.dumps({"profile": {"info_cache": {
            "Default": {"name": "Work", "user_name": "work@example.com"}}}}))
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.dir),
                    "XDG_CONFIG_HOME": str(self.dir / "config"), "XDG_STATE_HOME": str(self.dir / "state"),
                    "XDG_CACHE_HOME": str(self.dir / "cache"), "ACCOUNTS_DASH_DRY_RUN": "1",
                    "ACCOUNTS_DASH_CHROME": "chrome", "ACCOUNTS_DASH_CHROME_DIR": str(chrome)}
        self.command = [sys.executable, str(load_settings({}).launcher)]
        self.registry = self.dir / "config" / "accounts-dash" / "accounts.json"
        self.state = self.dir / "state" / "accounts-dash"

    def run_tool(self, *args):
        return subprocess.run([*self.command, *args], env=self.env, capture_output=True, text=True, timeout=30)

    def write_registry(self, text):
        self.registry.parent.mkdir(parents=True, exist_ok=True)
        self.registry.write_text(text)

    def test_list_open_and_what_they_write(self):
        self.assertEqual(self.run_tool("list").stdout, "The registry is empty. Run: accounts-dash ui\n")
        self.write_registry(json.dumps({"version": 2, "groups": [], "accounts": [
            dict(stored("a1", env="prod"), **{**FILLED, "env": "prod", "created": 1})]}))
        listed = self.run_tool("list", "github")
        self.assertIn("GitHub", listed.stdout)
        self.assertIn("work@example.com", listed.stdout)
        opened = self.run_tool("open", "github", "-w", "--port", "1")
        self.assertEqual(opened.returncode, 0, opened.stderr)
        self.assertIn("DRY RUN: chrome --profile-directory=Default --new-window https://github.com/", opened.stdout)
        self.assertEqual(json.loads(self.registry.read_text())["accounts"][0]["open_count"], 1)
        self.assertEqual(self.registry.stat().st_mode & 0o777, 0o600)         # private to the user
        missing = self.run_tool("open", "nothing-like-this")
        self.assertEqual((missing.returncode, missing.stderr), (1, "No accounts match.\n"))

    def test_a_registry_file_that_is_something_else_is_named_and_left_alone(self):
        for text, reason in [("{}", "It has no list of accounts."), ("[]", "It has no list of accounts."),
                             ('{"accounts": [{"id": "x"}]}', "Account 1 has no text for “service”."),
                             ('{"accounts": [{"id": "x", "service": "x", "profile": "Default", "url": "--load-extension=/tmp/x"}]}',
                              "Account 1 has an address that does not start with http:// or https://."),
                             ("{ not json", None)]:
            self.write_registry(text)
            for argv in (["list"], ["open", "x", "--port", "1"], ["export"]):
                done = self.run_tool(*argv)
                self.assertEqual((done.returncode, done.stdout), (1, ""), (text, argv))
                self.assertNotIn("Traceback", done.stderr)
                self.assertIn(str(self.registry), done.stderr)
                if reason:
                    self.assertEqual(done.stderr, f"{self.registry} is not a registry this tool can use. {reason}\n")
            self.assertEqual(self.registry.read_text(), text)

    def test_serve_then_stop(self):
        port = str(free_port())
        server = subprocess.Popen([*self.command, "serve", "--port", port], env=self.env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.kill)
        self.assertEqual(server.stdout.readline(), f"accounts-dash on http://127.0.0.1:{port}  (registry: {self.registry})\n")
        self.assertTrue(cli.server_running(int(port)))
        pidfile = self.state / f"server-{port}.pid"
        self.assertEqual((pidfile.read_text(), pidfile.stat().st_mode & 0o777), (str(server.pid), 0o600))

        self.assertEqual(self.run_tool("stop").stdout, "The server is not running.\n")       # that is another port
        self.assertEqual(self.run_tool("stop", "--port", port).stdout, "Server stopped.\n")
        self.assertEqual(server.wait(timeout=10), 0)
        self.assertFalse(pidfile.exists())
        self.assertFalse(cli.server_running(int(port)))
        self.assertEqual(self.run_tool("stop", "--port", port).stdout, "The server is not running.\n")

    def test_serve_with_a_tunnel_prints_the_link_that_signs_in(self):
        port = str(free_port())
        program = fake_cloudflared(self.dir)
        server = subprocess.Popen([*self.command, "serve", "--tunnel", "--port", port],
                                  env=dict(self.env, ACCOUNTS_DASH_CLOUDFLARED=str(program)), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.kill)
        said = [server.stdout.readline() for _ in range(4)]
        self.assertEqual(said[:3], [f"accounts-dash on http://127.0.0.1:{port}  (registry: {self.registry})\n",
                                    f"Also on https://{TUNNEL_HOST}, through a Cloudflare tunnel, until this server stops.\n",
                                    "Whoever has this link can use the dashboard, so send it only to yourself:\n"])
        self.assertRegex(said[3], rf"^  https://{TUNNEL_HOST}/enter#key=[A-Za-z0-9_-]{{32}}\n$")
        self.assertEqual(json.loads(Path(f"{program}.args").read_text())[-1], f"http://127.0.0.1:{port}")
        tunnel_pid = self.child_of(server.pid)

        def far(path, key=None, cookie=None):
            """What cloudflared would pass on to the server → (status, the session it was given)."""
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}", data=json.dumps({"key": key}).encode() if key else None,
                headers={"Host": TUNNEL_HOST, "Cf-Ray": "1", "X-Accounts-Dash": "1", "Origin": f"https://{TUNNEL_HOST}",
                         "Cookie": cookie or ""})
            try:
                with urllib.request.urlopen(request, timeout=5) as answer:
                    return answer.status, (answer.headers.get("Set-Cookie") or "").split(";")[0]
            except urllib.error.HTTPError as refused:
                with refused:
                    return refused.code, ""

        self.assertEqual(far("/api/state"), (401, ""))
        self.assertEqual(far("/api/enter", key="guess"), (400, ""))
        status, session = far("/api/enter", key=said[3].strip().partition("#key=")[2])
        self.assertEqual(status, 200)
        self.assertEqual(far("/api/state", cookie=session), (200, ""))
        self.assertTrue(cli.server_running(int(port)))              # and from this computer as before

        self.assertEqual(self.run_tool("stop", "--port", port).stdout, "Server stopped.\n")
        self.assertEqual(server.wait(timeout=10), 0)
        self.assertTrue(wait_until(lambda: not Path(f"/proc/{tunnel_pid}").exists()))     # the tunnel ends with the server

    def child_of(self, pid):
        """The one process this process started."""
        children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
        self.assertEqual(len(children), 1, children)
        return children[0]

    def test_serve_with_a_tunnel_that_cannot_be_made_stops_with_the_reason(self):
        for program, reason in [(self.dir / "nothing-here", "was not found. A tunnel needs Cloudflare's cloudflared"),
                                (fake_cloudflared(self.dir, says=CLOUDFLARED_FAILS, stays=False),
                                 "cloudflared gave no address for the tunnel. Its last lines: ")]:
            port = str(free_port())
            done = subprocess.run([*self.command, "serve", "--tunnel", "--port", port], capture_output=True, text=True,
                                  env=dict(self.env, ACCOUNTS_DASH_CLOUDFLARED=str(program)), timeout=30)
            self.assertEqual(done.returncode, 1)
            self.assertIn(reason, done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            self.assertNotIn("#key=", done.stdout + done.stderr)
            self.assertFalse((self.state / f"server-{port}.pid").exists())
            self.assertFalse(cli.server_running(int(port)))

    def test_ui_starts_the_server_once_and_leaves_it_running(self):
        port = str(free_port())
        self.addCleanup(self.run_tool, "stop", "--port", port)
        first = self.run_tool("--port", port, "ui")
        self.assertEqual((first.returncode, first.stderr), (0, ""))
        self.assertEqual(first.stdout, f"DRY RUN: chrome --profile-directory=Default --app=http://127.0.0.1:{port}/\n"
                                       f"Dashboard: http://127.0.0.1:{port}/\n")
        pidfile = self.state / f"server-{port}.pid"
        pid = pidfile.read_text()
        self.assertIn(f"accounts-dash on http://127.0.0.1:{port}", (self.state / "server.log").read_text())
        self.assertEqual(self.run_tool("ui", "--port", port).stdout, first.stdout)
        self.assertEqual(pidfile.read_text(), pid)              # the same server
        self.assertEqual(self.run_tool("stop", "--port", port).stdout, "Server stopped.\n")
        self.assertTrue(wait_until(lambda: not pidfile.exists() and not cli.server_running(int(port))))
