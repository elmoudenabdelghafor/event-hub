"""Run each local assessment scenario, failing fast."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


if __name__ == "__main__":
    for action in ("seed", "identity", "checkout"):
        run("scripts/local.py", action)
    run("scripts/outage.py")
    run("scripts/local.py", "replay")
    run("-m", "unittest", "-v",
        "tests.test_architecture.ArchitectureTests.test_import_linter_rejects_cross_service_import",
        "tests.integration.test_booking_store.BookingStoreTests")
