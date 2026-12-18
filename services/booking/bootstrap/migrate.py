"""Owner-only migration job for Booking."""
import os
from pathlib import Path

import psycopg
from psycopg import sql


def migrate(db, password):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7001)")
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='booking_app'").fetchone():
            db.execute("CREATE ROLE booking_app LOGIN")
        db.execute(sql.SQL("ALTER ROLE booking_app NOSUPERUSER NOBYPASSRLS PASSWORD {}")
                   .format(sql.Literal(password)))
        db.execute("CREATE TABLE IF NOT EXISTS booking_migrations (version text PRIMARY KEY)")
        folder = Path(__file__).resolve().parents[1] / "adapters"
        for path in sorted(folder.glob("*.sql")):
            if db.execute("INSERT INTO booking_migrations VALUES (%s) ON CONFLICT DO NOTHING "
                          "RETURNING version", (path.name,)).fetchone():
                if path.name == "001_streams.sql":
                    db.execute(Path("libs/platform_common/outbox.sql").read_text())
                db.execute(path.read_text())


if __name__ == "__main__":
    with psycopg.connect() as db:
        migrate(db, os.environ["BOOKING_APP_PASSWORD"])
