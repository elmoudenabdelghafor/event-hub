"""Gateway-owned identity registry. The auth provider owns passwords."""
from contextlib import contextmanager
from typing import Literal
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    refund_policy: Literal["full", "none", "partial"] = "full"
    fee_bps: int = Field(default=0, ge=0, le=10000, strict=True)
    channels: list[Literal["email", "sms"]] = Field(default=["email"], min_length=1)
    branding: str = Field(min_length=1, max_length=80)


@contextmanager
def transaction():
    with psycopg.connect(connect_timeout=4) as db:
        yield db


def initialize():
    with transaction() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS tenants (
                id uuid PRIMARY KEY, name text NOT NULL UNIQUE, config jsonb NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memberships (
                subject uuid PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants(id),
                role text NOT NULL CHECK (role IN ('tenant_admin', 'organizer_staff'))
            )
        """)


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
