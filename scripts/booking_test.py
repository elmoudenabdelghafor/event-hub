"""Run Booking tests against an isolated native PostgreSQL installation on PATH."""
import secrets
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

import psycopg

from services.booking.bootstrap.migrate import migrate
from tests.integration.test_booking_store import BookingStoreTests


def setup(cls):
    root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
    data = str(root / "data")
    password = secrets.token_hex(24)
    cls.owner_password = password
    pwfile = root / "password"
    pwfile.write_text(password)
    subprocess.run(["initdb", "-D", data, "-U", "postgres", "-A", "scram-sha-256",
                    "--pwfile", str(pwfile), "--no-sync", "--encoding=UTF8", "--locale=C"],
                   check=True, stdout=subprocess.DEVNULL)
    pwfile.unlink()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    subprocess.run(["pg_ctl", "-D", data, "-l", str(root / "server.log"), "-o",
                    f"-h 127.0.0.1 -p {port}", "-w", "start"], check=True)
    cls.addClassCleanup(subprocess.run, ["pg_ctl", "-D", data, "-w", "stop"], check=True)
    params = dict(host="127.0.0.1", port=port, dbname="postgres", autocommit=True)
    cls.owner = cls.enterClassContext(psycopg.connect(**params, user="postgres", password=password))
    cls.app = dict(params, user="booking_app", password=secrets.token_hex(24))
    migrate(cls.owner, cls.app["password"])
    migrate(cls.owner, cls.app["password"])


if __name__ == "__main__":
    class NativeBookingTests(BookingStoreTests):
        setUpClass = classmethod(setup)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(NativeBookingTests)
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
