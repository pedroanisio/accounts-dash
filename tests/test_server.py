"""The HTTP layer, over a real socket on a free port, with in-memory stand-ins behind it."""
import contextlib
import dataclasses
import http.client
import io
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from accounts_dash.config import base_url
from accounts_dash.server.api import SESSION_COOKIE, Context
from accounts_dash.server.router import Response, Router
from accounts_dash.server.transport import CSP, DashServer
from accounts_dash.usecases.icons import SiteIcons
from accounts_dash.usecases.remote_access import MAX_WRONG, RemoteAccess
from accounts_dash.usecases.tab_reuse import TabReuse

from .fakes import (FakeBrowser, FakeHistory, FakeIconSource, MemoryHelperLog, MemoryIconCache, MemoryStore, account)

WRITE = {"X-Accounts-Dash": "1"}


class Routes(unittest.TestCase):
    def setUp(self):
        self.router = Router()
        for method, pattern in [("GET", "/api/ping"), ("GET", "/api/icon/*"), ("PUT", "/api/accounts/{id}"),
                                ("POST", "/api/groups/order"), ("PUT", "/api/groups/{id}"),
                                ("POST", "/api/accounts/{id}/groups")]:
            self.router.add(method, pattern)(pattern)       # the "handler" is the pattern, to tell them apart

    def found(self, method, path):
        match = self.router.match(method, path)
        return match and (match[0].handler, match[1])

    def test_the_three_kinds_of_pattern(self):
        self.assertEqual(self.found("GET", "/api/ping"), ("/api/ping", {}))
        self.assertEqual(self.found("GET", "/api/icon/a.example"), ("/api/icon/*", {"rest": "a.example"}))
        self.assertEqual(self.found("GET", "/api/icon/../../x"), ("/api/icon/*", {"rest": "../../x"}))
        self.assertEqual(self.found("PUT", "/api/accounts/ab12"), ("/api/accounts/{id}", {"id": "ab12"}))
        self.assertEqual(self.found("POST", "/api/accounts/ab12/groups"), ("/api/accounts/{id}/groups", {"id": "ab12"}))

    def test_no_match(self):
        for method, path in [("POST", "/api/ping"), ("GET", "/api/ping/"), ("GET", "/api/pin"),
                             ("PUT", "/api/accounts"), ("PUT", "/api/accounts/a/b"), ("DELETE", "/api/accounts/a")]:
            self.assertIsNone(self.router.match(method, path), (method, path))

    def test_an_exact_path_wins_over_a_named_part(self):
        self.assertEqual(self.found("POST", "/api/groups/order"), ("/api/groups/order", {}))
        self.assertEqual(self.found("PUT", "/api/groups/order"), ("/api/groups/{id}", {"id": "order"}))

    def test_what_a_route_says_about_body_and_status(self):
        self.router.add("POST", "/x", body=10, status=201)(print)
        route, _ = self.router.match("POST", "/x")
        self.assertEqual((route.body_limit, route.status), (10, 201))
        self.assertIsNone(self.router.match("GET", "/api/ping")[0].body_limit)
        self.assertEqual(Response(200).cache, "no-store")


class ServerCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        web = Path(tmp.name)
        (web / "index.html").write_text("<!doctype html><title>Accounts</title>")
        (web / "app.js").write_text("'use strict';")
        (web / "secret.txt").write_text("not served")
        (web / "js").mkdir()
        (web / "js" / "logic.js").write_text("export const one = 1;")
        (web / "js" / "notes.txt").write_text("not served")
        (web / "js" / "inner.js").mkdir()

        self.store, self.browser, self.log, self.notes = MemoryStore(), FakeBrowser(), MemoryHelperLog(), []
        self.server = DashServer(0)                         # any free port
        self.addCleanup(self.server.server_close)
        self.port = self.server.port
        self.server.context = Context(
            store=self.store, browser=self.browser, history=FakeHistory({"Default": [("gitlab.com", 5, 9)]}),
            icons=SiteIcons(self.browser, FakeIconSource({"Default": {"github.com": b"\x89PNG"}}), MemoryIconCache()),
            helper_log=self.log, tabs=TabReuse(self.browser, self.log, notify=self.notes.append),
            web_dir=web, base_url=base_url(self.port))
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

        self.stderr = io.StringIO()                         # the server's log lines
        redirect = contextlib.redirect_stderr(self.stderr)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

        self.conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(self.conn.close)

    def ask(self, method, path, body=None, headers=None, conn=None):
        """→ (status, parsed JSON or raw bytes, response)"""
        conn = conn or self.conn
        headers = dict(WRITE if method != "GET" else {}, **(headers or {}))
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        if raw and response.getheader("Content-Type") == "application/json":
            raw = json.loads(raw)
        return response.status, raw, response

    def raw(self, text):
        """Send these bytes on a new connection → everything the server sent until it closed."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(text.replace("\n", "\r\n").replace("PORT", str(self.port)).encode())
            chunks = []
            while True:
                chunk = sock.recv(65536)        # times out if the server keeps the connection open
                if not chunk:
                    return b"".join(chunks).decode()
                chunks.append(chunk)

    def add(self, **more):
        status, body, _ = self.ask("POST", "/api/accounts", {"accounts": [account(**more)]})
        self.assertEqual(status, 201, body)
        return body["accounts"][0]


class Api(ServerCase):
    def test_ping_and_the_headers_on_every_answer(self):
        status, body, response = self.ask("GET", "/api/ping")
        self.assertEqual((status, body), (200, {"app": "accounts-dash"}))
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.getheader("Content-Security-Policy"), CSP)

    def test_only_the_listed_page_files_are_served(self):
        status, body, response = self.ask("GET", "/")
        self.assertEqual((status, response.getheader("Content-Type")), (200, "text/html; charset=utf-8"))
        self.assertIn(b"<title>Accounts</title>", body)
        self.assertEqual(self.ask("GET", "/app.js")[0], 200)
        for path in ("/secret.txt", "/index.html", "/../secret.txt", "/%2e%2e/secret.txt", "//secret.txt"):
            self.assertEqual(self.ask("GET", path)[:2], (404, {"error": "Not found."}), path)

    def test_the_pages_modules_are_served_and_nothing_else_from_their_folder(self):
        status, body, response = self.ask("GET", "/js/logic.js")
        self.assertEqual((status, body), (200, b"export const one = 1;"))
        self.assertEqual(response.getheader("Content-Type"), "text/javascript; charset=utf-8")
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        for path in ("/js/", "/js/nope.js", "/js/notes.txt", "/js/inner.js", "/js/../app.js", "/js/%2e%2e/app.js",
                     "/js/../secret.txt", "/js//logic.js", "/js/logic.js/", "/js/LOGIC.JS", "/js"):
            self.assertEqual(self.ask("GET", path)[:2], (404, {"error": "Not found."}), path)
        self.assertEqual(self.ask("POST", "/js/logic.js", {})[0], 404)

    def test_an_account_from_added_to_deleted(self):
        acc = self.add()
        status, state, _ = self.ask("GET", "/api/state")
        self.assertEqual([a["id"] for a in state["accounts"]], [acc["id"]])
        self.assertEqual(state["site_icons"], ["github.com"])
        status, body, _ = self.ask("PUT", f"/api/accounts/{acc['id']}", account(label="main"))
        self.assertEqual((status, body["account"]["label"]), (200, "main"))
        self.assertEqual(self.ask("DELETE", f"/api/accounts/{acc['id']}")[0], 200)
        self.assertEqual(self.ask("DELETE", f"/api/accounts/{acc['id']}")[0], 404)
        self.assertEqual(self.store.data["accounts"], [])

    def test_what_the_user_got_wrong_is_400_with_the_reason(self):
        for body, message in [({"accounts": [account(service="")]}, "Service is required."),
                              (b"{ not json", "Request body is not valid JSON."),
                              (b"[1, 2]", "Request body must be a JSON object."),
                              (b" " * 65537, "Request is too large.")]:
            self.conn.close()       # the too-large answer closes the connection
            self.assertEqual(self.ask("POST", "/api/accounts", body)[:2], (400, {"error": message}))
        self.assertEqual(self.store.saves, 0)

    def test_a_profile_that_is_not_text_is_the_users_mistake_and_not_a_crash(self):
        for profile in (["Default"], {"dir": "Default"}, 7, None, "Nobody"):
            for path, body in [("/api/identity", {"profile": profile, "name": "x"}), ("/api/open-profile", {"profile": profile})]:
                self.assertEqual(self.ask("POST", path, body)[:2], (400, {"error": "Unknown Chrome profile."}), (path, profile))
        self.assertEqual((self.browser.launched, self.store.saves), ([], 0))
        self.assertNotIn("Traceback", self.stderr.getvalue())

    def test_what_is_not_there_is_404(self):
        for method, path, body in [("POST", "/api/open/nope", {}), ("PUT", "/api/accounts/nope", account()),
                                   ("DELETE", "/api/accounts/nope", None), ("GET", "/api/nope", None)]:
            self.assertEqual(self.ask(method, path, body)[0], 404, path)
        self.assertEqual(self.browser.launched, [])

    def test_opening_an_account_goes_through_the_reuse_address(self):
        acc = self.add()
        self.assertEqual(self.ask("POST", f"/api/open/{acc['id']}", {})[0], 200)
        profile, link, new_window, _app = self.browser.launched[0]
        self.assertEqual((profile, new_window), ("Default", False))
        self.assertTrue(link.startswith(f"http://127.0.0.1:{self.port}/accounts-dash/go/{acc['id']}?t="), link)
        # Chrome loads that address. No helper in this profile: it forwards to the account.
        status, _, response = self.ask("GET", link[len(base_url(self.port)):])
        self.assertEqual((status, response.getheader("Location")), (302, "https://github.com/"))
        self.assertEqual(self.log.profiles, {"Default": False})
        status, page, _ = self.ask("GET", f"/accounts-dash/go/{acc['id']}?t=guess")
        self.assertEqual(status, 404)
        self.assertIn(b"This link has expired", page)

    def test_only_the_helper_can_claim_a_ticket(self):
        acc = self.add()
        self.ask("POST", f"/api/open/{acc['id']}", {})
        path = self.browser.launched[0][1][len(base_url(self.port)):]
        helper = {"X-Accounts-Dash-Helper": "1"}
        self.assertEqual(self.ask("GET", path, headers=helper)[0], 204)
        claim = path.replace("/accounts-dash/go/", "/api/go/")
        self.assertEqual(self.ask("GET", claim)[0], 404)                    # not the helper
        self.assertEqual(self.ask("GET", claim, headers=helper)[:2],
                         (200, {"app": "accounts-dash", "url": "https://github.com/", "start": "https://github.com/",
                                "strict": False, "switch_to": ""}))

    def test_an_account_opened_through_another_address_needs_a_helper_that_knows_of_it(self):
        acc = self.add(url="https://site.example/four", via="https://id.example/switch?to=4")
        helper = {"X-Accounts-Dash-Helper": "1"}

        def claim(version):
            self.ask("POST", f"/api/open/{acc['id']}", {})
            path = self.browser.launched.pop()[1][len(base_url(self.port)):]
            self.ask("GET", path, headers=helper)
            return self.ask("GET", path.replace("/accounts-dash/go/", "/api/go/") + version, headers=helper)[:2]
        self.assertEqual(claim("&v=2"), (200, {"app": "accounts-dash", "url": "https://site.example/four",
                                               "start": "https://id.example/switch?to=4", "strict": False,
                                               "switch_to": ""}))
        self.assertEqual(self.browser.launched, [])
        self.assertEqual(claim("")[0], 409)         # an older helper: the dashboard opens the tab
        self.assertEqual(self.browser.launched, [("Default", "https://id.example/switch?to=4", False, False)])

    def test_the_helper_is_told_which_account_to_pick_and_reports_how_it_went(self):
        acc = self.add(url="https://www.instagram.com/", switch_to="second.account")
        helper = {"X-Accounts-Dash-Helper": "1"}
        self.ask("POST", f"/api/open/{acc['id']}", {})
        path = self.browser.launched.pop()[1][len(base_url(self.port)):]
        self.ask("GET", path, headers=helper)
        claim = path.replace("/accounts-dash/go/", "/api/go/")
        self.assertEqual(self.ask("GET", claim + "&v=3", headers=helper)[1]["switch_to"], "second.account")
        report = path.replace("/accounts-dash/go/", "/api/go-outcome/")
        self.assertEqual(self.ask("GET", report + "&outcome=switched")[0], 404)                      # not the helper
        self.assertEqual(self.ask("GET", report + "&outcome=made-up", headers=helper)[0], 400)
        self.assertEqual(self.ask("GET", report, headers=helper)[0], 400)
        self.assertEqual(self.notes, [])
        self.assertEqual(self.ask("GET", report + "&outcome=switched", headers=helper)[:2], (200, {}))
        self.assertEqual(self.notes, ["switch to second.account: done"])
        self.assertEqual(self.ask("GET", report + "&outcome=switched", headers=helper)[0], 409)      # once
        # A version that is not a small number is an old helper's.
        for version in ("&v=abc", "&v=-3", "&v=99999999999999999999", "&v=%C2%B3"):
            self.ask("POST", f"/api/open/{acc['id']}", {})
            path = self.browser.launched.pop()[1][len(base_url(self.port)):]
            self.assertEqual(self.ask("GET", path.replace("/accounts-dash/go/", "/api/go/") + version, headers=helper)[0], 200)
            self.assertIn("older version", self.notes.pop())

    def test_icon_export_import_and_discover(self):
        self.add()
        self.ask("GET", "/api/state")       # looks the icons up
        status, png, response = self.ask("GET", "/api/icon/github.com")
        self.assertEqual((status, png, response.getheader("Content-Type")), (200, b"\x89PNG", "image/png"))
        self.assertEqual(self.ask("GET", "/api/icon/..%2F..%2Fetc%2Fpasswd")[0], 404)
        status, text, response = self.ask("GET", "/api/export")
        self.assertRegex(response.getheader("Content-Disposition"), r'^attachment; filename="accounts-dash-\d{4}-\d\d-\d\d\.json"$')
        export = json.loads(text)
        status, body, _ = self.ask("POST", "/api/import", {"data": export, "dry_run": True})
        self.assertEqual((status, body["report"]["applied"], body["report"]["accounts"]["duplicates"]), (200, False, 1))
        status, body, _ = self.ask("POST", "/api/discover")
        self.assertEqual([s["service"] for s in body["suggestions"]], ["GitLab"])


class WhoMayAsk(ServerCase):
    def test_another_host_name_is_refused(self):                # DNS rebinding
        for host in ("evil.example", f"evil.example:{self.port}", "127.0.0.1", f"127.0.0.1:{self.port + 1}"):
            status, body, _ = self.ask("GET", "/api/ping", headers={"Host": host}, conn=http.client.HTTPConnection("127.0.0.1", self.port, timeout=5))
            self.assertEqual((status, body), (403, {"error": "Forbidden."}), host)
        self.assertEqual(self.ask("GET", "/api/ping", headers={"Host": f"localhost:{self.port}"})[0], 200)

    def test_a_change_needs_the_header_a_web_page_cannot_send(self):
        body = json.dumps({"accounts": [account()]})
        answer = self.raw(f"POST /api/accounts HTTP/1.1\nHost: 127.0.0.1:PORT\nContent-Type: text/plain\nContent-Length: {len(body)}\n\n{body}")
        self.assertTrue(answer.startswith("HTTP/1.1 403 "), answer)
        self.assertEqual(answer.count("HTTP/1.1"), 1)           # refused and closed; the body was not read as a request
        self.assertEqual(self.store.data["accounts"], [])

    def test_a_change_from_another_website_is_refused_even_with_the_header(self):
        for origin, expected in [("https://evil.example", 403), (f"http://127.0.0.1:{self.port + 1}", 403),
                                 (f"http://127.0.0.1:{self.port}", 201), (f"http://localhost:{self.port}", 201)]:
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            self.addCleanup(conn.close)
            status = self.ask("POST", "/api/accounts", {"accounts": [account()]}, headers={"Origin": origin}, conn=conn)[0]
            self.assertEqual(status, expected, origin)


TUNNEL = "some-words.trycloudflare.com"
CLOUDFLARE = {"Host": TUNNEL, "Cf-Ray": "8f1e2d3c4b5a6978-GRU", "Cf-Connecting-Ip": "203.0.113.7",
              "X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https"}       # what cloudflared adds


class TunnelCase(ServerCase):
    """The same server, asked as cloudflared asks it: from this machine, naming the tunnel's host."""

    def setUp(self):
        super().setUp()
        web = self.server.context.web_dir
        (web / "enter.html").write_text("<!doctype html><title>Accounts: sign in</title>")
        (web / "enter.js").write_text("'use strict';")
        (web / "enter.css").write_text("body { margin: 0; }")
        (web / "style.css").write_text("body { margin: 0; }")
        (web / "icon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        self.remote = RemoteAccess()
        self.server.context = dataclasses.replace(self.server.context, remote=self.remote)
        self.remote.publish(TUNNEL)
        self.session = ""

    def far(self, method, path, body=None, headers=None, session=None):
        """Ask through the tunnel, as a browser on its page would → (status, body, response)."""
        sent = dict(CLOUDFLARE)
        if method != "GET":
            sent["Origin"] = f"https://{TUNNEL}"
        session = self.session if session is None else session
        if session:
            sent["Cookie"] = f"theme=dark; {SESSION_COOKIE}={session}"
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)    # a refusal closes the connection
        self.addCleanup(conn.close)
        return self.ask(method, path, body, dict(sent, **(headers or {})), conn)

    def sign_in(self):
        status, body, response = self.far("POST", "/api/enter", {"key": self.remote.key})
        self.assertEqual((status, body), (200, {}))
        cookie = response.getheader("Set-Cookie")
        self.session = cookie.split(";")[0].partition("=")[2]
        return cookie


class WithoutATunnel(ServerCase):
    def test_what_a_proxy_passed_on_is_refused(self):
        here = f"127.0.0.1:{self.port}"
        for headers in (CLOUDFLARE, dict(CLOUDFLARE, Host=here), {"Host": here, "X-Forwarded-For": "203.0.113.7"},
                        {"Host": here, "Cf-Ray": "1"}, {"Host": here, "Forwarded": "for=203.0.113.7"}):
            for path in ("/api/ping", "/", "/enter", "/api/state"):
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
                self.addCleanup(conn.close)
                status, body, _ = self.ask("GET", path, headers=headers, conn=conn)
                self.assertEqual((status, body), (403, {"error": "Forbidden."}), (headers, path))

    def test_there_is_nothing_to_sign_in_to(self):
        self.assertEqual(self.ask("POST", "/api/enter", {"key": "x"})[:2], (404, {"error": "Not found."}))


class ThroughTheTunnel(TunnelCase):
    def test_nothing_of_the_dashboard_is_answered_before_sign_in(self):
        self.add()
        for method, path in [("GET", "/api/state"), ("GET", "/api/ping"), ("GET", "/api/export"), ("GET", "/app.js"),
                             ("GET", "/js/logic.js"), ("GET", "/style.css"), ("GET", "/api/icon/github.com"),
                             ("GET", "/nothing"), ("POST", "/api/accounts"), ("POST", "/api/open-profile"),
                             ("DELETE", "/api/accounts/x")]:
            status, body, _ = self.far(method, path, {} if method == "POST" else None)
            self.assertEqual((status, body), (401, {"error": "Sign in again, with the link the server printed when it started."}),
                             (method, path))
        for session in ("x", self.remote.key, "ça"):
            self.assertEqual(self.far("GET", "/api/state", session=session)[0], 401, session)
        self.assertEqual(self.browser.launched, [])
        self.assertEqual(len(self.store.data["accounts"]), 1)

    def test_the_dashboards_address_leads_to_the_sign_in_page(self):
        status, _, response = self.far("GET", "/")
        self.assertEqual((status, response.getheader("Location")), (303, "/enter"))
        for path, ctype in [("/enter", "text/html; charset=utf-8"), ("/enter.js", "text/javascript; charset=utf-8"),
                            ("/enter.css", "text/css; charset=utf-8"), ("/icon.svg", "image/svg+xml")]:
            status, _, response = self.far("GET", path)
            self.assertEqual((status, response.getheader("Content-Type")), (200, ctype), path)
            self.assertEqual(response.getheader("Content-Security-Policy"), CSP)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")

    def test_the_key_signs_in_and_the_session_is_kept_from_scripts_and_from_other_sites(self):
        cookie = self.sign_in()
        self.assertEqual(cookie, f"{SESSION_COOKIE}={self.session}; Path=/; Secure; HttpOnly; SameSite=Strict")
        self.assertTrue(SESSION_COOKIE.startswith("__Host-"))
        self.assertNotIn(self.remote.key, cookie)
        self.assertEqual(self.far("GET", "/")[0], 200)
        self.assertEqual(self.far("GET", "/api/ping")[:2], (200, {"app": "accounts-dash"}))
        status, body, _ = self.far("POST", "/api/accounts", {"accounts": [account()]})
        self.assertEqual((status, len(self.store.data["accounts"])), (201, 1), body)
        self.assertNotIn(self.remote.key, self.stderr.getvalue())       # the log has the requests, not the key
        self.assertNotIn(self.session, self.stderr.getvalue())

    def test_a_wrong_key_is_refused_and_a_few_of_them_close_sign_in(self):
        for key in ("guess", "", None, 5):
            self.remote = RemoteAccess()
            self.remote.publish(TUNNEL)
            self.server.context = dataclasses.replace(self.server.context, remote=self.remote)
            status, body, response = self.far("POST", "/api/enter", {"key": key})
            self.assertEqual((status, body, response.getheader("Set-Cookie")), (400, {"error": "That is not the key."}, None))
        for _ in range(MAX_WRONG - 1):
            self.far("POST", "/api/enter", {"key": "guess"})
        status, body, response = self.far("POST", "/api/enter", {"key": self.remote.key})
        self.assertEqual((status, body, response.getheader("Set-Cookie")),
                         (409, {"error": "Too many wrong keys. Try again in a minute."}, None))
        self.assertEqual(self.far("POST", "/api/enter", {"key": "x" * 5000})[0], 400)      # and no long body is read

    def test_a_change_must_come_from_the_dashboards_own_page(self):
        self.sign_in()
        send = {"accounts": [account()]}
        for headers in ({"Origin": "https://evil.example"}, {"Origin": f"http://{TUNNEL}"},
                        {"Origin": f"http://127.0.0.1:{self.port}"}, {"Origin": "null"}, {"X-Accounts-Dash": "0"}):
            self.assertEqual(self.far("POST", "/api/accounts", send, headers=headers)[0], 403, headers)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        no_origin = dict(CLOUDFLARE, Cookie=f"{SESSION_COOKIE}={self.session}")
        self.assertEqual(self.ask("POST", "/api/accounts", send, no_origin, conn)[0], 403)
        self.assertEqual(self.far("POST", "/api/enter", {"key": self.remote.key}, headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.store.data["accounts"], [])

    def test_another_host_is_not_the_tunnel(self):
        self.sign_in()
        for host in ("other-words.trycloudflare.com", f"{TUNNEL}:443", f"127.0.0.1:{self.port}", f"localhost:{self.port}", "evil.example"):
            self.assertEqual(self.far("GET", "/api/ping", headers={"Host": host})[0], 403, host)
        self.assertEqual(self.far("GET", "/api/ping", headers={"Host": TUNNEL.upper()})[0], 200)

    def test_the_tab_helpers_addresses_are_for_this_computer_only(self):
        self.sign_in()
        acc = self.add(url="https://github.com/")
        link = self.server.context.reuse_link(self.store.data["accounts"][0], self.store.data["accounts"])
        ticket = link.partition("?t=")[2]
        mark = {"X-Accounts-Dash-Helper": "1"}
        for path in (f"/accounts-dash/go/{acc['id']}?t={ticket}", f"/api/go/{acc['id']}?t={ticket}&v=3",
                     f"/api/go-outcome/{acc['id']}?t={ticket}&outcome=switched"):
            self.assertEqual(self.far("GET", path, headers=mark)[0], 403, path)
        self.assertEqual(self.ask("GET", f"/accounts-dash/go/{acc['id']}?t={ticket}", headers=mark)[0], 204)   # from here: answered

    def test_on_this_computer_nothing_changed(self):
        self.assertEqual(self.ask("GET", "/api/ping")[:2], (200, {"app": "accounts-dash"}))
        self.assertEqual(self.ask("GET", "/")[0], 200)
        self.add()
        self.assertEqual(self.ask("POST", "/api/accounts", {"accounts": [account()]},
                                  headers={"Origin": f"https://{TUNNEL}"})[0], 403)      # the tunnel's page, without the tunnel


class AnswerAfterTheWork(ServerCase):
    def test_saved_is_only_answered_after_the_registry_was_saved(self):
        self.add()
        self.store.fail_on_save = True
        status, body, _ = self.ask("POST", "/api/accounts", {"accounts": [account(service="AWS")]})
        self.assertEqual((status, body), (500, {"error": "Internal error: No space left on device"}))
        self.assertEqual(self.ask("DELETE", f"/api/accounts/{self.store.data['accounts'][0]['id']}")[0], 500)
        self.assertEqual([a["service"] for a in self.store.data["accounts"]], ["GitHub"])
        self.assertIn("error handling POST /api/accounts: OSError('No space left on device')", self.stderr.getvalue())
        # The server is still up.
        self.store.fail_on_save = False
        self.assertEqual(self.ask("GET", "/api/ping")[0], 200)

    def test_a_refused_request_does_not_save(self):
        self.add()
        saves = self.store.saves
        self.assertEqual(self.ask("PUT", "/api/accounts/nope", account())[0], 404)
        self.assertEqual(self.ask("PUT", "/api/groups/nope", {"name": "x"})[0], 404)
        self.assertEqual(self.ask("POST", "/api/accounts", {"accounts": [account(url="ftp://x")]})[0], 400)
        self.assertEqual(self.store.saves, saves)


class RequestBodies(ServerCase):
    """A body is read or the connection is closed, so it is never taken for the next request."""

    SMUGGLED = b"DELETE /api/accounts/a1 HTTP/1.1\r\nHost: x\r\n\r\n"

    def test_a_body_on_a_route_that_takes_none_is_thrown_away(self):
        for method, path, expected in [("POST", "/api/discover", 200), ("DELETE", "/api/accounts/nope", 404),
                                       ("POST", "/api/nothing-here", 404)]:
            self.assertEqual(self.ask(method, path, self.SMUGGLED)[0], expected, path)
            self.assertIsNotNone(self.conn.sock, path)              # the connection stayed open
            # The next request on the same connection is answered as itself.
            self.assertEqual(self.ask("GET", "/api/ping")[:2], (200, {"app": "accounts-dash"}), path)

    def test_two_requests_sent_at_once_get_two_answers(self):
        answer = self.raw("POST /api/discover HTTP/1.1\nHost: 127.0.0.1:PORT\nX-Accounts-Dash: 1\nContent-Length: 5\n\nhello"
                          "GET /api/ping HTTP/1.1\nHost: 127.0.0.1:PORT\nConnection: close\n\n")
        self.assertEqual((answer.count("HTTP/1.1 200 "), answer.count("HTTP/1.1 ")), (2, 2))
        self.assertTrue(answer.endswith('{"app": "accounts-dash"}'), answer)

    def test_a_body_too_large_to_throw_away_closes_the_connection(self):
        answer = self.raw("POST /api/discover HTTP/1.1\nHost: 127.0.0.1:PORT\nX-Accounts-Dash: 1\nContent-Length: 70000\n\n")
        self.assertTrue(answer.startswith("HTTP/1.1 200 "), answer)    # returning at all means the server closed it

    def test_a_length_that_is_not_a_number_is_refused(self):
        for length in ("abc", "-5", "1.5", "0x10", "٣"):
            request = f"POST /api/accounts HTTP/1.1\nHost: 127.0.0.1:PORT\nX-Accounts-Dash: 1\nContent-Length: {length}\n\n"
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
                sock.sendall(request.replace("\n", "\r\n").replace("PORT", str(self.port)).encode())
                answer = b""
                while chunk := sock.recv(65536):
                    answer += chunk
            self.assertTrue(answer.startswith(b"HTTP/1.1 400 "), (length, answer))
            self.assertTrue(answer.endswith(b'{"error": "Content-Length must be a whole number."}'), (length, answer))
        self.assertEqual(self.store.saves, 0)
