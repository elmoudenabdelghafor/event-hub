"""Tenant-scoped unit of work. The outer transaction can include inventory writes."""
from contextlib import contextmanager

import psycopg
from psycopg.types.json import Jsonb

from libs.platform_common.events import EventEnvelope
from libs.platform_common.outbox import enqueue
from libs.platform_common.tenant import tenant_id
from ..application.streams import Record, VersionConflict
from .codec import decode, encode


@contextmanager
def transaction(db, *, rollback=False):
    if db.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
        raise RuntimeError("Expected idle Booking connection")
    with db.transaction(force_rollback=rollback):
        scope = tenant_id()
        db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(scope),))
        yield PostgresStore(db, scope)


class PostgresStore:
    def __init__(self, db, scope):
        self.db = db
        self.scope = scope

    def check_scope(self):
        if self.scope != tenant_id() or self.db.info.transaction_status != psycopg.pq.TransactionStatus.INTRANS:
            raise RuntimeError("Inactive Booking transaction")

    def load(self, key):
        self.check_scope()
        rows = self.db.execute("""
            SELECT position, kind, schema_version, payload FROM booking_events
            WHERE tenant_id=%s AND stream_id=%s ORDER BY position
        """, (self.scope, key))
        return [Record(position, decode(kind, version, data))
                for position, kind, version, data in rows]

    def append(self, key, expected, events):
        self.check_scope()
        if not events or type(expected) is not int or expected < 0:
            raise ValueError("Expected a non-negative version and at least one event")
        # Savepoint: a rejected batch leaves no partial writes even if the caller catches it.
        with self.db.transaction():
            current = self.db.execute("""
                SELECT coalesce(max(position),0) FROM booking_events
                WHERE tenant_id=%s AND stream_id=%s
            """, (self.scope, key)).fetchone()[0]
            if current != expected:
                raise VersionConflict(key)
            for position, event in enumerate(events, expected + 1):
                kind, version, data = encode(event)
                message = EventEnvelope(event_type=kind, version=version, payload={
                    "stream_id": str(key), "position": position, "data": data})
                # Concurrent writers can both read the same head. Only one can insert it.
                row = self.db.execute("""
                    INSERT INTO booking_events
                    (tenant_id,stream_id,position,event_id,kind,schema_version,payload,occurred_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (tenant_id,stream_id,position) DO NOTHING RETURNING position
                """, (self.scope, key, position, message.event_id, kind, version,
                      Jsonb(data), message.occurred_at)).fetchone()
                if row is None:
                    raise VersionConflict(key)
                enqueue(self.db, message)
        return expected + len(events)
