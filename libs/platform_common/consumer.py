"""Shared infrastructure for tenant-scoped RabbitMQ consumers."""
import json
import os
import secrets
import time
from contextlib import contextmanager
from threading import Thread
from uuid import UUID

import psycopg
from fastapi import Header, HTTPException
from opentelemetry import propagate, trace
from psycopg import sql
from .broker import connection
from .tenant import tenant_scope


def internal(x_ops_key: str = Header()):
    if not secrets.compare_digest(x_ops_key, os.environ["OPS_INTERNAL_KEY"]):
        raise HTTPException(403, "Internal access required")


def provision(db):
    if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='consumer_app'").fetchone():
        db.execute("CREATE ROLE consumer_app LOGIN")
    db.execute(sql.SQL("ALTER ROLE consumer_app NOSUPERUSER NOBYPASSRLS PASSWORD {}")
               .format(sql.Literal(os.environ["APP_PASSWORD"])))
    db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")


def protect(db, *tables):
    for table in tables:
        db.execute(sql.SQL("""
            ALTER TABLE {0} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {0} FORCE ROW LEVEL SECURITY;
            DROP POLICY IF EXISTS scoped ON {0};
            CREATE POLICY scoped ON {0} TO consumer_app USING
              (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
            GRANT SELECT,INSERT ON {0} TO consumer_app;
        """).format(sql.Identifier(table)))


@contextmanager
def scoped(db, tenant):
    with tenant_scope(tenant), db.transaction():
        db.execute("SELECT set_config('app.tenant_id',%s,true)", (str(tenant),))
        yield db


def start(queue, handle, tracer, tick=None):
    def run():
        while True:
            try:
                with connection() as broker, psycopg.connect(autocommit=True) as db:
                    channel = broker.channel()
                    channel.queue_declare(queue, durable=True)
                    channel.confirm_delivery()
                    while True:
                        method, props, body = channel.basic_get(queue)
                        if method:
                            event = json.loads(body)
                            with tracer.start_as_current_span(
                                event["event_type"], context=propagate.extract(props.headers or {}),
                                kind=trace.SpanKind.CONSUMER
                            ), scoped(db, UUID(event["tenant_id"])):
                                handle(db, event)
                            channel.basic_ack(method.delivery_tag)
                        worked = tick(db, channel) if tick else False
                        if not method and not worked:
                            broker.sleep(0.4)
            except Exception as exc:
                print(queue, type(exc).__name__, getattr(exc, "sqlstate", ""), flush=True)
                time.sleep(2)
    Thread(target=run, daemon=True).start()
