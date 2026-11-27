import contextlib
import io
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from accounts_dash.adapters.chrome import Chrome, ChromeInstall, detect_chrome
from accounts_dash.adapters.chrome_favicons import ChromeFavicons
from accounts_dash.adapters.chrome_history import CHROME_EPOCH, ChromeHistory
from accounts_dash.adapters.helper_file import HelperFile
from accounts_dash.adapters.icon_cache import IconFolder
from accounts_dash.adapters.json_store import JsonStore
from accounts_dash.adapters.tunnel import ADDRESS, CloudflareTunnel
from accounts_dash.config import load_settings
from accounts_dash.domain.errors import UserError
from accounts_dash.domain.icons import PNG_MAGIC
from accounts_dash.ports import Unavailable

from .fakes import CLOUDFLARED_FAILS, CLOUDFLARED_SAYS, FILLED, TUNNEL_HOST, fake_cloudflared, stored


class TempDir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class Store(TempDir):
    def setUp(self):
        super().setUp()
        self.path = self.dir / "sub" / "accounts.json"
        self.store = JsonStore(self.path)

    def test_no_file_reads_as_an_empty_registry_and_writes_nothing(self):
        self.assertEqual(self.store.read(), {"version": 2, "accounts": [], "groups": [], "services": [], "identities": {}})
        self.assertFalse(self.path.exists())
        self.assertIsNone(self.store.backup("before-import"))

    def test_a_transaction_that_ends_saves(self):
        with self.store.transaction() as data:
            data["accounts"].append(stored(service="Café"))
        self.assertEqual(self.store.read()["accounts"], [dict(stored(service="Café"), **FILLED)])
        self.assertIn("Café", self.path.read_text())            # readable, not \u escapes
        self.assertFalse(self.path.with_suffix(".tmp").exists())

    def test_a_transaction_that_fails_leaves_the_file_as_it_was(self):
        with self.store.transaction() as data:
            data["accounts"].append(stored())
        before = self.path.read_bytes()
        with self.assertRaises(RuntimeError), self.store.transaction() as data:
            data["accounts"].clear()
            raise RuntimeError("halfway")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.path.with_suffix(".tmp").exists())

    def test_a_file_from_an_older_version_is_upgraded_when_read(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"accounts": [stored()]}))
        self.assertEqual(self.store.read()["version"], 2)
        self.assertEqual(self.store.read()["accounts"][0]["tags"], [])

    def test_a_damaged_file_is_reported_and_never_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{ not json")
        with self.assertRaisesRegex(UserError, "is not valid JSON"):
            self.store.read()
        with self.assertRaises(UserError), self.store.transaction() as data:
            data["accounts"].append(stored())
        self.assertEqual(self.path.read_text(), "{ not json")

    def test_a_file_that_is_not_a_registry_is_reported_and_never_overwritten(self):
        self.path.parent.mkdir(parents=True)
        for text, reason in [("{}", "It has no list of accounts."), ("[]", "It has no list of accounts."),
                             ('{"accounts": [{"id": "x"}]}', "Account 1 has no text for “service”.")]:
            self.path.write_text(text)
            message = f"{self.path} is not a registry this tool can use. {reason}"
            with self.assertRaises(UserError) as caught:
                self.store.read()
            self.assertEqual(str(caught.exception), message)
            with self.assertRaises(UserError), self.store.transaction() as data:
                data["accounts"] = []
            self.assertEqual(self.path.read_text(), text)

    def test_backup_is_a_copy_next_to_the_registry(self):
        with self.store.transaction() as data:
            data["accounts"].append(stored())
        copy = self.store.backup("before-import")
        self.assertEqual(copy, str(self.path.with_name("accounts.before-import.json")))
        self.assertEqual(Path(copy).read_bytes(), self.path.read_bytes())


class SmallFiles(TempDir):
    def test_helper_file(self):
        log = HelperFile(self.dir / "state" / "helper.json")
        self.assertEqual(log.seen(), {})
        log.note("Default", True)
        log.note("Profile 1", False)
        log.note("Default", True)
        self.assertEqual(HelperFile(log.path).seen(), {"Default": True, "Profile 1": False})
        log.path.write_text('{"Default": "yes", "Profile 1": true}')
        self.assertEqual(log.seen(), {"Profile 1": True})        # what is not yes or no is ignored
        log.path.write_text("garbage")
        self.assertEqual(log.seen(), {})

    def test_icon_folder(self):
        cache = IconFolder(self.dir / "icons")
        self.assertFalse(cache.has("a.example"))
        self.assertIsNone(cache.read("a.example"))
        cache.save("a.example", b"png")
        self.assertEqual((cache.has("a.example"), cache.read("a.example")), (True, b"png"))
        self.assertEqual([p.name for p in cache.folder.iterdir()], ["a.example.png"])

    def test_icon_folder_that_cannot_be_written(self):
        (self.dir / "icons").write_text("a file where the folder should be")
        with self.assertRaises(Unavailable):
            IconFolder(self.dir / "icons").save("a.example", b"png")


class ChromeFiles(TempDir):
    def setUp(self):
        super().setUp()
        self.install = ChromeInstall(["chrome", "--flag"], self.dir, "custom")
        (self.dir / "Default").mkdir()

    def db(self, name, script):
        con = sqlite3.connect(self.dir / "Default" / name)
        con.executescript(script)
        con.commit()
        con.close()

    def test_profiles_in_chromes_order(self):
        (self.dir / "Local State").write_text(json.dumps({"profile": {
            "profiles_order": ["Profile 1", "Gone"],
            "info_cache": {
                "Default": {"name": "Work", "user_name": "work@example.com", "hosted_domain": "example.com", "is_managed": 1},
                "Profile 1": {"user_name": "me@example.org", "hosted_domain": "NO_HOSTED_DOMAIN"},
            }}}))
        self.assertEqual(Chrome(self.install, 0o022).profiles(), [
            {"dir": "Profile 1", "name": "Profile 1", "email": "me@example.org", "domain": "", "managed": False},
            {"dir": "Default", "name": "Work", "email": "work@example.com", "domain": "example.com", "managed": True},
        ])

    def test_a_profile_list_of_another_shape_gives_what_can_be_read_of_it(self):
        chrome = Chrome(self.install, 0o022)
        work = {"dir": "Default", "name": "Work", "email": "work@example.com", "domain": "", "managed": False}
        info = {"name": "Work", "user_name": "work@example.com"}
        for local_state, profiles in [
            ([], []), ("text", []), (None, []), (7, []),
            ({}, []), ({"profile": []}, []), ({"profile": {}}, []), ({"profile": {"info_cache": ["Default"]}}, []),
            ({"profile": {"info_cache": {"Default": info}, "profiles_order": "Default"}}, [work]),
            ({"profile": {"info_cache": {"Default": info}, "profiles_order": {"Default": 1}}}, [work]),
            ({"profile": {"info_cache": {"Default": info}, "profiles_order": [["Default"], {}, 3, None, "Default", "Default"]}}, [work]),
            ({"profile": {"info_cache": {"Profile 1": "gone", "Default": info, "Profile 2": None, "Profile 3": []}}}, [work]),
            ({"profile": {"info_cache": {"Default": {"name": ["Work"], "user_name": {"a": 1}, "hosted_domain": 5, "is_managed": "yes"}}}},
             [{"dir": "Default", "name": "Default", "email": "", "domain": "", "managed": True}]),
        ]:
            (self.dir / "Local State").write_text(json.dumps(local_state))
            self.assertEqual(chrome.profiles(), profiles, local_state)

    def test_no_chrome_or_no_readable_profile_list(self):
        self.assertEqual(Chrome(self.install, 0o022).profiles(), [])       # no Local State
        (self.dir / "Local State").write_text("{ not json")
        self.assertEqual(Chrome(self.install, 0o022).profiles(), [])
        nothing = Chrome(None, 0o022)
        self.assertEqual((nothing.available, nothing.label, nothing.profiles()), (False, None, []))
        with self.assertRaisesRegex(UserError, "Chrome was not found"):
            nothing.launch("Default")

    def test_launch_builds_one_argument_per_value_and_no_shell(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            chrome = Chrome(self.install, 0o022, dry_run=True)
            chrome.launch("Profile 1", "https://a.example/?q=1&r=$(id)", new_window=True)
            chrome.launch("Default", "http://127.0.0.1:8377/", app=True)
            chrome.launch("Default")
        self.assertEqual(out.getvalue().splitlines(), [
            "DRY RUN: chrome --flag '--profile-directory=Profile 1' --new-window 'https://a.example/?q=1&r=$(id)'",
            "DRY RUN: chrome --flag --profile-directory=Default --app=http://127.0.0.1:8377/",
            "DRY RUN: chrome --flag --profile-directory=Default",
        ])

    def test_launch_gives_chrome_nothing_but_a_web_address(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            chrome = Chrome(self.install, 0o022, dry_run=True)
            for url in ("--load-extension=/tmp/x", "-incognito", "file:///etc/passwd", "javascript:alert(1)",
                        "chrome://settings", "github.com", "http://["):
                for app in (False, True):
                    with self.assertRaisesRegex(UserError, "only given addresses that start with http:// or https://"):
                        chrome.launch("Default", url, app=app)
        self.assertEqual(out.getvalue(), "")        # nothing was started

    def test_the_extension_is_copied_only_for_the_sandboxed_chrome(self):
        source = self.dir / "extension"
        source.mkdir()
        (source / "manifest.json").write_text("{}")
        self.assertEqual(Chrome(self.install, 0o022).extension_folder(source), source)
        data_dir = self.dir / "config" / "google-chrome"
        data_dir.mkdir(parents=True)
        # What it is called makes no difference; only whether it is sandboxed.
        named = Chrome(ChromeInstall(["chrome"], data_dir, "Google Chrome (Flatpak)"), 0o022)
        self.assertEqual(named.extension_folder(source), source)
        flatpak = Chrome(ChromeInstall(["flatpak"], data_dir, "Chrome", sandboxed=True), 0o022)
        copy = flatpak.extension_folder(source)
        self.assertEqual(copy, self.dir / "config" / "accounts-dash-helper")
        self.assertTrue((copy / "manifest.json").is_file())

    def test_settings_can_name_the_chrome_to_use(self):
        settings = load_settings({"ACCOUNTS_DASH_CHROME": "my-chrome --x 'a b'", "ACCOUNTS_DASH_CHROME_DIR": str(self.dir)}, home=self.dir)
        self.assertEqual(detect_chrome(settings), ChromeInstall(["my-chrome", "--x", "a b"], self.dir, "custom"))
        self.assertFalse(detect_chrome(settings).sandboxed)
        settings = load_settings({"ACCOUNTS_DASH_CHROME": "/usr/bin/flatpak run org.chromium.Chromium",
                                  "ACCOUNTS_DASH_CHROME_DIR": str(self.dir)}, home=self.dir)
        self.assertTrue(detect_chrome(settings).sandboxed)

    def test_history_gives_host_count_time_and_path_per_address(self):
        last = (1_700_000_000 + CHROME_EPOCH) * 1_000_000
        self.db("History", f"""
            CREATE TABLE urls (url TEXT, visit_count INTEGER, last_visit_time INTEGER);
            INSERT INTO urls VALUES ('https://GitHub.com/Org/repo?tab=a/b#L1', 4, {last});
            INSERT INTO urls VALUES ('https://github.com/', NULL, 0);
            INSERT INTO urls VALUES ('http://plain.example/', 9, {last});
        """)
        original = (self.dir / "Default" / "History").read_bytes()
        history = ChromeHistory(self.install)
        self.assertEqual([tuple(v) for v in history.visits("Default")],
                         [("github.com", 4, 1_700_000_000, "Org/repo"), ("github.com", 0, 0, "")])
        self.assertEqual((self.dir / "Default" / "History").read_bytes(), original)
        self.assertEqual(list(history.visits("Profile 9")), [])
        self.assertEqual(list(ChromeHistory(None).visits("Default")), [])

    def test_history_that_is_not_a_database(self):
        (self.dir / "Default" / "History").write_text("not sqlite" * 200)
        with self.assertRaises(Unavailable):
            list(ChromeHistory(self.install).visits("Default"))

    def test_favicons(self):
        self.db("Favicons", """
            CREATE TABLE icon_mapping (page_url TEXT, icon_id INTEGER);
            CREATE TABLE favicon_bitmaps (icon_id INTEGER, width INTEGER, image_data BLOB);
            INSERT INTO icon_mapping VALUES ('https://wiki.example/start', 1);
            INSERT INTO icon_mapping VALUES ('https://other.example/', 2);
            INSERT INTO icon_mapping VALUES ('https://broken.example/', 3);
        """)
        con = sqlite3.connect(self.dir / "Default" / "Favicons")
        con.executemany("INSERT INTO favicon_bitmaps VALUES (?, ?, ?)", [
            (1, 16, PNG_MAGIC + b"16"), (1, 32, PNG_MAGIC + b"32"), (2, 32, PNG_MAGIC + b"other"), (3, 32, b"GIF89a")])
        con.commit()
        con.close()
        icons = ChromeFavicons(self.install)
        found = icons.find("Default", {"wiki.example": set(), "broken.example": set(), "unseen.example": set()})
        self.assertEqual(found, {"wiki.example": PNG_MAGIC + b"32"})
        self.assertEqual(icons.find("Profile 9", {"wiki.example": set()}), {})
        (self.dir / "Default" / "Favicons").write_text("not sqlite" * 200)
        with self.assertRaises(Unavailable):
            icons.find("Default", {"wiki.example": set()})


class Settings(TempDir):
    def test_defaults_follow_the_home_folder(self):
        settings = load_settings({}, home=self.dir)
        self.assertEqual(settings.data_file, self.dir / ".config/accounts-dash/accounts.json")
        self.assertEqual(settings.pidfile(8377), self.dir / ".local/state/accounts-dash/server-8377.pid")
        self.assertEqual(settings.icon_dir, self.dir / ".cache/accounts-dash/icons")
        self.assertFalse(settings.dry_run)
        for needed in (settings.launcher, settings.web_dir / "index.html", settings.extension_dir / "manifest.json"):
            self.assertTrue(needed.is_file(), needed)

    def test_the_environment_overrides_them(self):
        settings = load_settings({"XDG_CONFIG_HOME": "/c", "XDG_STATE_HOME": "/s", "XDG_CACHE_HOME": "/k",
                                  "ACCOUNTS_DASH_DATA": "/d/reg.json", "ACCOUNTS_DASH_DRY_RUN": "1"}, home=self.dir)
        self.assertEqual((str(settings.config_dir), str(settings.log_file), str(settings.icon_dir), str(settings.data_file), settings.dry_run),
                         ("/c/accounts-dash", "/s/accounts-dash/server.log", "/k/accounts-dash/icons", "/d/reg.json", True))



class Tunnel(TempDir):
    """With a program that prints what cloudflared prints: the real one needs Cloudflare."""

    def start(self, **program):
        self.notes = []
        self.tunnel = CloudflareTunnel(str(fake_cloudflared(self.dir, **program)), notify=self.notes.append, start_seconds=10)
        self.addCleanup(self.tunnel.stop)
        return self.tunnel.start(8377)

    def test_the_address_is_read_from_what_cloudflared_prints(self):
        self.assertEqual(self.start(), TUNNEL_HOST)
        self.assertEqual(json.loads((self.dir / "cloudflared.args").read_text()),
                         ["tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8377"])
        process = self.tunnel._process
        self.assertIsNone(process.poll())           # it runs for as long as the tunnel is wanted
        self.tunnel.stop()
        self.assertIsNotNone(process.poll())
        self.tunnel.stop()                          # twice is once
        self.assertEqual(self.notes, [])

    def test_only_a_tunnels_address_is_one(self):
        for line, host in [(CLOUDFLARED_SAYS[4], TUNNEL_HOST), (CLOUDFLARED_FAILS[1], None),
                           ("see https://developers.cloudflare.com/cloudflare-one/", None),
                           ("https://evil.example/?x=https://a-b.trycloudflare.com.evil.example", None),
                           ("http://a-b.trycloudflare.com", None), ("https://a.b.trycloudflare.com", None)]:
            found = ADDRESS.search(line)
            self.assertEqual(found and found.group(1), host, line)

    def test_no_address_is_an_error_with_what_cloudflared_said(self):
        with self.assertRaises(UserError) as failed:
            self.start(says=CLOUDFLARED_FAILS, stays=False)
        self.assertEqual(str(failed.exception), "cloudflared gave no address for the tunnel. Its last lines: "
                                                + " | ".join(CLOUDFLARED_FAILS))
        self.assertIsNone(self.tunnel._process)

    def test_a_cloudflared_that_says_nothing_is_stopped(self):
        self.tunnel = CloudflareTunnel(str(fake_cloudflared(self.dir, says=[])), start_seconds=0.5)
        with self.assertRaises(UserError) as failed:
            self.tunnel.start(8377)
        self.assertIn("it printed nothing", str(failed.exception))
        self.assertIsNone(self.tunnel._process)

    def test_without_cloudflared_it_says_what_to_install(self):
        with self.assertRaises(UserError) as failed:
            CloudflareTunnel(str(self.dir / "nothing-here")).start(8377)
        self.assertIn("was not found", str(failed.exception))
        self.assertIn("https://github.com/cloudflare/cloudflared", str(failed.exception))
        self.assertIn("ACCOUNTS_DASH_CLOUDFLARED", str(failed.exception))

    def test_a_tunnel_that_ends_by_itself_is_noted(self):
        self.start()
        self.tunnel._process.kill()
        end = time.monotonic() + 5
        while not self.notes and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual(self.notes, ["the tunnel is closed: cloudflared ended. The dashboard still answers on this computer."])
