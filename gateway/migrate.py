"""Privileged one-shot registry migration. Never run in the API process."""
import os
from pathlib import Path

import psycopg
from psycopg import sql


def migrate(db, password):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(20261217)")
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='eventhub_registry'").fetchone():
            db.execute("CREATE ROLE eventhub_registry LOGIN")
        db.execute(sql.SQL("""
            ALTER ROLE eventhub_registry LOGIN NOSUPERUSER NOBYPASSRLS
                NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT PASSWORD {}
        """).format(sql.Literal(password)))
        db.execute("CREATE TABLE IF NOT EXISTS registry_migrations (version text PRIMARY KEY)")
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if db.execute("INSERT INTO registry_migrations VALUES (%s) "
                          "ON CONFLICT DO NOTHING RETURNING version", (path.name,)).fetchone():
                db.execute(path.read_text(encoding="utf-8"))
                print("Applied", path.name)


if __name__ == "__main__":
    with psycopg.connect(connect_timeout=5) as connection:
        migrate(connection, os.environ["REGISTRY_APP_PASSWORD"])
