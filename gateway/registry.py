"""Gateway-owned identity registry. The auth provider owns passwords."""
from contextlib import contextmanager
from typing import Literal
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from libs.platform_common.tenant import tenant_id


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    refund_policy: Literal["full", "none", "partial"] = "full"
    fee_bps: int = Field(default=0, ge=0, le=10000, strict=True)
    channels: list[Literal["email", "sms"]] = Field(default=["email"], min_length=1)
    branding: str = Field(min_length=1, max_length=80)


@contextmanager
def scoped_transaction(db):
    """Set tenant only within a top-level transaction, including on reused connections."""
    if db.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
        raise RuntimeError("Expected an idle registry connection")
    with db.transaction():
        db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id()),))
        yield db


@contextmanager
def transaction():
    with psycopg.connect(connect_timeout=4) as db, scoped_transaction(db):
        yield db


def initialize():
    with psycopg.connect(connect_timeout=4) as db:
        safe = db.execute("""
            SELECT current_user = 'eventhub_registry' AND NOT rolsuper AND NOT rolbypassrls
                AND row_security_active('tenants') AND row_security_active('memberships')
            FROM pg_roles WHERE rolname = current_user
        """).fetchone()
        if safe != (True,):
            raise RuntimeError("Registry requires an RLS-restricted application role")


def register(db, tenant: UUID, name: str, config: Settings):
    db.execute("INSERT INTO tenants VALUES (%s, %s, %s)",
               (tenant, name, Jsonb(config.model_dump())))


def bind(db, subject: UUID, tenant: UUID, role: str):
    db.execute("INSERT INTO memberships VALUES (%s, %s, %s)", (subject, tenant, role))


def lookup(subject: UUID, tenant: UUID, role: str):
    with transaction() as db:
        row = db.execute("""
            SELECT name, config FROM tenants t JOIN memberships m ON t.id=m.tenant_id
            WHERE m.subject=%s AND t.id=%s AND m.role=%s
        """, (subject, tenant, role)).fetchone()
        if row:
            return {"tenant_id": str(tenant), "name": row[0], "config": row[1]}


def update(tenant: UUID, config: Settings):
    with transaction() as db:
        db.execute("UPDATE tenants SET config=%s WHERE id=%s",
                   (Jsonb(config.model_dump()), tenant))
    return config


def blocked(subject: UUID):
    with psycopg.connect(connect_timeout=4) as db:
        return bool(db.execute("SELECT 1 FROM blocked_users WHERE subject=%s", (subject,)).fetchone())


def directory():
    with psycopg.connect(connect_timeout=4) as db:
        return [{"tenant_id": key, "name": name} for key, name in
                db.execute("SELECT * FROM organizer_directory()").fetchall()]


def blocked_subjects():
    with psycopg.connect(connect_timeout=4) as db:
        return {str(row[0]) for row in db.execute("SELECT subject FROM blocked_users")}


def staff_ids():
    with transaction() as db:
        return {str(row[0]) for row in db.execute(
            "SELECT subject FROM memberships WHERE role='organizer_staff'")}


def remove_staff(subject):
    with transaction() as db:
        return db.execute("DELETE FROM memberships WHERE subject=%s AND tenant_id=%s "
                          "AND role='organizer_staff'", (subject, tenant_id())).rowcount


def set_block(subject: UUID, block: bool):
    with psycopg.connect(connect_timeout=4) as db:
        if block:
            db.execute("INSERT INTO blocked_users(subject) VALUES (%s) ON CONFLICT DO NOTHING",
                       (subject,))
        else:
            db.execute("DELETE FROM blocked_users WHERE subject=%s", (subject,))
