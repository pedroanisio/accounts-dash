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

from ..domain.errors import Conflict, NotFound, UserError
from .api import Context, router
from .router import BODY_LIMIT, Request, Response

HELPER_HEADER = "X-Accounts-Dash-Helper"
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"


class DashServer(ThreadingHTTPServer):
    """Listens on this machine only."""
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
        if not self._allowed(write=method != "GET"):
            self.close_connection = True
            return self._send(Response(403, {"error": "Forbidden."}))
        self._send(self._answer(method, split.path, dict(urllib.parse.parse_qsl(split.query))))

    def _allowed(self, write: bool) -> bool:
        # Host check stops DNS rebinding; the custom header and Origin check
        # stop other websites from driving the launcher.
        port = self.server.port
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        if write:
            if self.headers.get("X-Accounts-Dash") != "1":
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
                return False
        return True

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
                method, path, params, query, body, helper=self.headers.get(HELPER_HEADER) == "1"))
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
