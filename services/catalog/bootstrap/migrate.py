from pathlib import Path
import os

import psycopg
from psycopg import sql


def migrate(db, app_password, relay_password):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(6001)")
        for role, password in [("catalog_app", app_password), ("catalog_relay", relay_password)]:
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
            db.execute(sql.SQL("ALTER ROLE {} NOSUPERUSER NOBYPASSRLS PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(password)))
        db.execute("CREATE TABLE IF NOT EXISTS catalog_migrations (version text PRIMARY KEY)")
        folder = Path(__file__).resolve().parents[1] / "adapters"
        for path in sorted(folder.glob("*.sql")):
            if db.execute("INSERT INTO catalog_migrations VALUES (%s) ON CONFLICT DO NOTHING "
                          "RETURNING version", (path.name,)).fetchone():
                if path.name == "001_catalog.sql":
                    db.execute(Path("libs/platform_common/outbox.sql").read_text())
                db.execute(path.read_text())


if __name__ == "__main__":
    with psycopg.connect() as db:
        migrate(db, os.environ["CATALOG_APP_PASSWORD"], os.environ["CATALOG_RELAY_PASSWORD"])
