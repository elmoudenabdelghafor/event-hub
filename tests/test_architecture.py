import ast
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = {"catalog", "booking", "payment", "notification", "reporting"}
ALLOWED = {
    "domain": {"domain"},
    "application": {"domain", "application"},
    "adapters": {"domain", "application", "adapters"},
    "bootstrap": {"domain", "application", "adapters", "bootstrap"},
}


def imports(path, source):
    package = path.parts[:-1]
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")
        elif isinstance(node, ast.ImportFrom):
            base = list(package[:len(package) - node.level + 1]) if node.level else []
            if node.module:
                base.extend(node.module.split("."))
            for alias in node.names:
                yield base + alias.name.split(".")


def violations(path, source):
    owner = path.parts[1]
    layer = path.parts[2]
    for target in imports(path, source):
        if target[0] != "services":
            continue
        if target[1:2] != [owner] or (
            layer in ALLOWED and len(target) > 2 and target[2] not in ALLOWED[layer]
        ):
            yield ".".join(target)


class ArchitectureTests(unittest.TestCase):
    def test_import_linter_rejects_cross_service_import(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copy(ROOT / ".importlinter", root)
            for package in ("services", "gateway", "libs"):
                shutil.copytree(ROOT / package, root / package,
                                ignore=shutil.ignore_patterns("__pycache__"))
            probe = root / "services/booking/domain/forbidden_probe.py"
            probe.write_text("import services.payment.domain\n", encoding="utf-8")
            result = subprocess.run(["lint-imports"], cwd=root, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("services.booking.domain.forbidden_probe", result.stdout)
            self.assertIn("services.payment.domain", result.stdout)

    def test_layout(self):
        for service in SERVICES:
            package = ROOT / "services" / service
            for directory in [package, *(package / layer for layer in ALLOWED)]:
                self.assertTrue((directory / "__init__.py").is_file(), str(directory))

    def test_service_imports(self):
        for service in SERVICES:
            for file in (ROOT / "services" / service).rglob("*.py"):
                path = file.relative_to(ROOT)
                with self.subTest(path=path):
                    self.assertEqual(list(violations(path, file.read_text("utf-8"))), [])

    def test_forbidden_examples(self):
        path = Path("services/booking/domain/order.py")
        for statement in (
            "import services.payment.domain",
            "from services import catalog",
            "from ..adapters import database",
            "from ...notification import adapters",
        ):
            with self.subTest(statement=statement):
                self.assertTrue(list(violations(path, statement)))

    def test_inward_dependency(self):
        path = Path("services/booking/application/create.py")
        self.assertEqual(list(violations(path, "from ..domain import order")), [])
