"""Each part of the package may import only the parts named for it here."""
import ast
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "accounts_dash"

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
NO_IO = {"os", "shutil", "subprocess", "socket", "sqlite3", "fcntl", "http", "tempfile", "urllib.request"}


def imports(path):
    """→ (parts of this package, other modules) that the file imports."""
    inside, outside = set(), set()
    depth = len(path.relative_to(PACKAGE).parts)        # 1 for app.py, 2 for domain/hosts.py
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            outside.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level:
            outside.add(node.module)
        elif isinstance(node, ast.ImportFrom) and node.level == depth:      # from the package's top
            inside.update([node.module.split(".")[0]] if node.module else [alias.name for alias in node.names])
    return inside, outside


class Layers(unittest.TestCase):
    def test_imports_point_inwards_only(self):
        seen = set()
        for path in sorted(PACKAGE.rglob("*.py")):
            part = path.relative_to(PACKAGE).with_suffix("").parts[0]
            if part == "__init__":
                continue
            seen.add(part)
            inside, outside = imports(path)
            inside -= {part, "__doc__"}
            self.assertLessEqual(inside, ALLOWED[part], f"{path.relative_to(PACKAGE)} imports {sorted(inside - ALLOWED[part])}")
            if part in PURE:
                self.assertFalse(outside & NO_IO, f"{path.relative_to(PACKAGE)} imports {sorted(outside & NO_IO)}")
        self.assertEqual(seen, set(ALLOWED))

    def test_nothing_outside_the_standard_library(self):
        import sys
        for path in PACKAGE.rglob("*.py"):
            for module in imports(path)[1]:
                self.assertIn(module.split(".")[0], sys.stdlib_module_names, path)
