"""Matching a request to the function that answers it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

BODY_LIMIT = 65536      # largest request body accepted, unless the route says otherwise


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    params: dict[str, str]      # the {named} parts of the route, or "rest" after a prefix
    query: dict[str, str]
    body: dict                  # the JSON object sent, {} when the route takes none
    helper: bool                # the tab helper extension marked this request


@dataclass(frozen=True)
class Response:
    status: int
    body: Any = b""             # bytes are sent as they are, anything else as JSON
    ctype: str = "application/json"
    headers: Iterable[tuple[str, str]] = ()
    cache: str = "no-store"


Handler = Callable[[Any, Request], Any]     # (context, request) -> Response, or data for a JSON answer


@dataclass(frozen=True)
class Route:
    method: str
    pattern: str
    handler: Handler
    body_limit: Optional[int]   # None: the route does not read a body
    status: int                 # the status when the handler returns plain data


@dataclass
class Router:
    """Three kinds of pattern, tried in this order:

      "/api/ping"             the path, exactly
      "/api/icon/*"           the path starts with this; the rest is params["rest"]
      "/api/accounts/{id}"    the same number of parts, with any text for a {name}
    """
    _exact: dict[tuple[str, str], Route] = field(default_factory=dict)
    _prefix: list[Route] = field(default_factory=list)
    _parts: list[tuple[list[str], Route]] = field(default_factory=list)

    def add(self, method: str, pattern: str, *, body: Optional[int] = None,
            status: int = 200) -> Callable[[Handler], Handler]:
        def register(handler: Handler) -> Handler:
            route = Route(method, pattern, handler, body, status)
            if pattern.endswith("*"):
                self._prefix.append(route)
            elif "{" in pattern:
                self._parts.append((pattern.strip("/").split("/"), route))
            else:
                self._exact[method, pattern] = route
            return handler
        return register

    def match(self, method: str, path: str) -> Optional[tuple[Route, dict[str, str]]]:
        route = self._exact.get((method, path))
        if route:
            return route, {}
        for route in self._prefix:
            if route.method == method and path.startswith(route.pattern[:-1]):
                return route, {"rest": path[len(route.pattern) - 1:]}
        parts = path.strip("/").split("/")
        for pattern, route in self._parts:
            if route.method != method or len(pattern) != len(parts):
                continue
            params = {}
            for want, got in zip(pattern, parts):
                if want.startswith("{"):
                    params[want[1:-1]] = got
                elif want != got:
                    break
            else:
                return route, params
        return None
