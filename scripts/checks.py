"""Run the same checks on Windows, in Make and in CI."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "unit": ("tests", "test_common.py"),
    "catalog": ("tests", "test_catalog.py"),
    "booking": ("tests", "test_booking.py"),
    "operations": ("tests", "test_operations.py"),
    "checkout": ("tests", "test_checkout.py"),
    "identity": ("tests", "test_identity.py"),
    "architecture": ("tests", "test_architecture.py"),
    "http": ("tests", "test_runtime.py"),
    "integration": ("tests/integration", "test*.py"),
}


def run(groups):
    rows = []
    for name in groups:
        folder, pattern = GROUPS[name]
        suite = unittest.TestLoader().discover(folder, pattern)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        passed = result.wasSuccessful() and result.testsRun > len(result.skipped)
        rows.append((name, result.testsRun, len(result.failures), len(result.errors),
                     len(result.skipped), "PASS" if passed else "FAIL"))
    print("| Level | Run | Failures | Errors | Skips | Result |")
    print("|---|---:|---:|---:|---:|---|")
    for row in rows:
        print("| " + " | ".join(map(str, row)) + " |")
    return int(any(row[-1] != "PASS" for row in rows))


if __name__ == "__main__":
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=["lint", "test", "integration", "test-report"])
    target = parser.parse_args().target
    if target == "lint":
        for command in (["ruff", "check", "."], ["lint-imports"]):
            status = subprocess.call(command)
            if status:
                sys.exit(status)
    elif target == "test":
        sys.exit(run([name for name in GROUPS if name != "integration"]))
    elif target == "integration":
        sys.exit(run(["integration"]))
    else:
        sys.exit(run(GROUPS))
