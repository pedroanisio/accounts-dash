"""Each part of the package may import only the parts named for it here, and the inner parts do no I/O.

This reads the source and runs none of it. It cannot see what code builds while it runs, such as
getattr(module, "op" + "en"). It is there to catch the ordinary mistake, not a determined one.
"""
import ast
import sys
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "accounts_dash"
NAME = PACKAGE.name

ALLOWED = {
    "config": set(),
    "domain": set(),
    "ports": {"domain"},
    "usecases": {"domain", "ports"},
    "adapters": {"config", "domain", "ports"},
    "server": {"domain", "ports", "usecases"},
    "app": {"config", "ports", "usecases", "adapters", "server"},
    "cli": {"config", "domain", "usecases", "app"},
}
PURE = {"domain", "ports", "usecases"}     # these touch no file, process, database or socket

# All that the pure parts may import from outside the package. A new name here is a decision, not a formality:
# pathlib is here only so that a port can say “this is a path”; what a path can do to the disk is in FILE_CALLS.
PURE_MAY_IMPORT = {"__future__", "dataclasses", "typing", "json", "re", "secrets", "threading", "time",
                   "urllib.parse", "pathlib"}
BUILTIN_CALLS = {"open", "print", "input", "exec", "eval", "compile", "breakpoint", "__import__"}
FILE_CALLS = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "mkdir", "rmdir", "unlink", "touch",
              "iterdir", "glob", "rglob", "chmod", "exists", "is_file", "is_dir", "stat", "lstat", "rename",
              "resolve", "expanduser", "home", "cwd", "samefile", "symlink_to", "hardlink_to", "readlink"}


def imports(source, depth):
    """→ (parts of this package, other modules) that the source imports.

    `depth` is how deep the file is in the package: 1 for app.py, 2 for domain/hosts.py.
    Other modules are given in full, “urllib.request” for `from urllib import request`.
    """
    inside, outside = set(), set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names = [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == depth:      # from the package's top
            names = [f"{NAME}.{node.module}"] if node.module else [f"{NAME}.{alias.name}" for alias in node.names]
        else:                                                               # from the file's own part
            continue
        for name in names:
            first, _, rest = name.partition(".")
            if first != NAME:
                outside.add(name)
            elif rest:
                inside.add(rest.split(".")[0])
    return inside, outside


def is_under(name, modules):
    """Whether the module, or a package it is in, is one of these: “os.path” is under “os”."""
    parts = name.split(".")
    return any(".".join(parts[:n]) in modules for n in range(1, len(parts) + 1))


def io_calls(source):
    """→ the calls in the source that read or write something outside the program, as “line 3: open()”."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in BUILTIN_CALLS:
            found.append((node.lineno, node.col_offset, f"{node.func.id}()"))
        elif isinstance(node.func, ast.Attribute) and node.func.attr in FILE_CALLS:
            found.append((node.lineno, node.col_offset, f".{node.func.attr}()"))
    return [f"line {line}: {call}" for line, _, call in sorted(found)]     # ast.walk is not in the order of the lines


def files():
    """→ (path in the package, the part it belongs to, how deep it is) for each source file."""
    for path in sorted(PACKAGE.rglob("*.py")):
        relative = path.relative_to(PACKAGE)
        yield relative, relative.with_suffix("").parts[0], len(relative.parts)


class Layers(unittest.TestCase):
    def test_imports_point_inwards_only(self):
        seen = set()
        for relative, part, depth in files():
            if part == "__init__":
                continue
            seen.add(part)
            inside = imports((PACKAGE / relative).read_text(), depth)[0] - {part, "__doc__"}   # cli.py shows the package's
            self.assertLessEqual(inside, ALLOWED[part], f"{relative} imports {sorted(inside - ALLOWED[part])}")
        self.assertEqual(seen, set(ALLOWED))

    def test_the_pure_parts_import_only_what_does_no_io(self):
        for relative, part, depth in files():
            if part in PURE:
                outside = imports((PACKAGE / relative).read_text(), depth)[1]
                refused = sorted(name for name in outside if not is_under(name, PURE_MAY_IMPORT))
                self.assertEqual(refused, [], f"{relative} imports {refused}")

    def test_the_pure_parts_call_nothing_that_reads_or_writes(self):
        for relative, part, _ in files():
            if part in PURE:
                self.assertEqual(io_calls((PACKAGE / relative).read_text()), [], relative)

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "Python 3.10 or later can list its standard library")
    def test_nothing_outside_the_standard_library(self):
        for relative, _, depth in files():
            for module in imports((PACKAGE / relative).read_text(), depth)[1]:
                self.assertIn(module.split(".")[0], sys.stdlib_module_names, relative)


class TheCheckItself(unittest.TestCase):
    """The tests above pass on today's code. These show that they would not pass on the wrong code."""

    def test_every_way_of_writing_an_import_is_seen(self):
        source = ("import os.path, json as j\n"
                  "from urllib import request\n"
                  "from typing import Optional\n"
                  "from . import hosts\n"                       # the file's own part
                  "from .errors import UserError\n"
                  "from .. import adapters, ports\n"
                  "from ..usecases.state import dashboard_state\n"
                  f"import {NAME}.server.api\n"
                  f"from {NAME}.app import build_app\n"
                  f"from {NAME} import cli\n"
                  "def later():\n"
                  "    import sqlite3\n")
        inside, outside = imports(source, depth=2)
        self.assertEqual(inside, {"adapters", "ports", "usecases", "server", "app", "cli"})
        self.assertEqual(outside, {"os.path", "json", "urllib.request", "typing.Optional", "sqlite3"})

    def test_a_file_at_the_top_of_the_package(self):
        inside, _ = imports("from . import config\nfrom .server.api import Context\n", depth=1)
        self.assertEqual(inside, {"config", "server"})

    def test_what_the_pure_parts_may_import(self):
        for name in ("json", "typing.Optional", "urllib.parse", "urllib.parse.urlsplit", "pathlib.Path"):
            self.assertTrue(is_under(name, PURE_MAY_IMPORT), name)
        for name in ("os", "os.path", "urllib", "urllib.request", "urllib.request.urlopen", "http.client", "shutil",
                     "subprocess", "socket", "sqlite3", "fcntl", "tempfile", "importlib", "io", "jsonschema"):
            self.assertFalse(is_under(name, PURE_MAY_IMPORT), name)

    def test_calls_that_read_or_write_are_found(self):
        source = ("data = open(path).read()\n"
                  "print(data)\n"
                  "text = path.read_text()\n"
                  "if folder.is_dir(): folder.mkdir()\n"
                  "os = __import__('os')\n"
                  "with path.open() as f: pass\n")
        self.assertEqual(io_calls(source), ["line 1: open()", "line 2: print()", "line 3: .read_text()", "line 4: .is_dir()",
                                            "line 4: .mkdir()", "line 5: __import__()", "line 6: .open()"])

    def test_calls_that_only_look_alike_are_left_alone(self):
        source = ("open_account(store, browser, account_id)\n"
                  "text = name.replace('a', 'b').strip()\n"
                  "browser.launch(profile)\n"
                  "def open(): pass\n"                          # defining is not calling
                  "known = path.exists\n")
        self.assertEqual(io_calls(source), [])
