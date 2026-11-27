"""HTTP itself: who may ask, reading the request, sending the answer.

Nothing here knows what an account is. A request is checked, matched to a route,
its body is read (or thrown away, for a route that takes none), the route's
function runs to the end, and only then is the answer sent. So an answer that
says "saved" is sent after the registry was saved.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional, Sequence

from ..domain.errors import Conflict, NotFound, UserError
from .api import LOCAL_ONLY, OPEN_TO_ALL, SESSION_COOKIE, Context, router
from .router import BODY_LIMIT, Request, Response

HELPER_HEADER = "X-Accounts-Dash-Helper"
# A request that was passed on by Cloudflare, or by any other proxy, carries at least one of these.
FORWARDED = ("Cf-Connecting-Ip", "Cf-Ray", "Cdn-Loop", "X-Forwarded-For", "X-Forwarded-Proto", "Forwarded")
FORBIDDEN = Response(403, {"error": "Forbidden."})
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"


class DashServer(ThreadingHTTPServer):
    """Listens on this machine only. A tunnel, when there is one, connects from this machine too."""
    context: Context

    def __init__(self, port: int) -> None:
        super().__init__(("127.0.0.1", port), Handler)

    @property
    def port(self) -> int:
        return self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    server_version = "accounts-dash"
    protocol_version = "HTTP/1.1"
    server: DashServer
    through_tunnel = False      # about the request being answered

    def log_message(self, fmt, *args):
        if self.command != "GET":
            sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def _handle(self, method: str) -> None:
        split = urllib.parse.urlsplit(self.path)
        refusal = self._refusal(method, split.path)
        if refusal:
            self.close_connection = True        # whatever the request carries is not read
            return self._send(refusal)
        self._send(self._answer(method, split.path, dict(urllib.parse.parse_qsl(split.query))))

    def _refusal(self, method: str, path: str) -> Optional[Response]:
        """→ what to answer instead of doing what was asked, or None when the request may go on."""
        write = method != "GET"
        port = self.server.port
        remote = self.server.context.remote
        host = (self.headers.get("Host") or "").lower()
        # Every connection comes from this machine, the tunnel's too. A request is the tunnel's when
        # it names the tunnel's host or was passed on by a proxy, and then it is never taken for one
        # that was made on this machine, whatever host it names.
        self.through_tunnel = bool(remote and remote.host and host == remote.host) or any(
            name in self.headers for name in FORWARDED)
        if not self.through_tunnel:
            # Host check stops DNS rebinding; the custom header and Origin check
            # stop other websites from driving the launcher.
            if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return FORBIDDEN
            return None if self._may_change(write, (f"http://127.0.0.1:{port}", f"http://localhost:{port}")) else FORBIDDEN

        if remote is None or not remote.host or host != remote.host:    # no tunnel was asked for, or this is not it
            return FORBIDDEN
        # A browser names the page's site in every request that changes something; here it must be this one.
        if not self._may_change(write, (f"https://{remote.host}",), named=True) or path.startswith(LOCAL_ONLY):
            return FORBIDDEN
        if (method, path) in OPEN_TO_ALL or remote.allows(self._cookie(SESSION_COOKIE)):
            return None
        if method == "GET" and path == "/":
            return Response(303, headers=[("Location", "/enter")])
        return Response(401, {"error": "Sign in again, with the link the server printed when it started."})

    def _may_change(self, write: bool, origins: Sequence[str], named: bool = False) -> bool:
        """Whether a request that changes something comes from the dashboard's own page.
        `named`: a request that does not say which site's page made it is refused as well."""
        if not write:
            return True
        if self.headers.get("X-Accounts-Dash") != "1":
            return False
        origin = self.headers.get("Origin")
        return origin in origins if origin or named else True

    def _cookie(self, wanted: str) -> str:
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == wanted:
                return value
        return ""

    def _answer(self, method: str, path: str, query: dict) -> Response:
        try:
            length = self._content_length()
            match = router.match(method, path)
            if match is None:
                self._discard(length)
                return Response(404, {"error": "Not found."})
            route, params = match
            if route.body_limit is None:
                self._discard(length)
                body = {}
            else:
                body = self._json(length, route.body_limit)
            result = route.handler(self.server.context, Request(
                method, path, params, query, body,
                helper=self.headers.get(HELPER_HEADER) == "1" and not self.through_tunnel))
            return result if isinstance(result, Response) else Response(route.status, result)
        except NotFound as exc:
            return Response(404, {"error": str(exc)})
        except Conflict as exc:
            return Response(409, {"error": str(exc)})
        except UserError as exc:
            return Response(400, {"error": str(exc)})
        except Exception as exc:  # keep the server up; report what broke
            sys.stderr.write(f"error handling {method} {path}: {exc!r}\n")
            return Response(500, {"error": f"Internal error: {exc}"})

    # Whatever the request carries is read or the connection is closed. A body left
    # unread on a connection that stays open would be parsed as the next request.

    def _content_length(self) -> int:
        text = self.headers.get("Content-Length") or "0"
        if not (text.isascii() and text.isdigit()):
            self.close_connection = True
            raise UserError("Content-Length must be a whole number.")
        return int(text)

    def _discard(self, length: int) -> None:
        if length > BODY_LIMIT:
            self.close_connection = True
        elif length:
            self.rfile.read(length)

    def _json(self, length: int, limit: int) -> dict:
        if length > limit:
            self.close_connection = True
            raise UserError("Request is too large.")
        if not length:
            return {}
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            raise UserError("Request body is not valid JSON.")
        if not isinstance(body, dict):
            raise UserError("Request body must be a JSON object.")
        return body

    def _send(self, response: Response) -> None:
        body = response.body
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(response.status)
        self.send_header("Content-Type", response.ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", response.cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        for name, value in response.headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)
