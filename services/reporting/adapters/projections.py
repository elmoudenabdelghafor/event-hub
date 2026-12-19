import hashlib
import json
from psycopg.types.json import Jsonb
from libs.platform_common.consumer import protect
from ..domain.sales import project


def schema(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS journal (
            seq bigserial PRIMARY KEY, tenant_id uuid NOT NULL, event_id uuid NOT NULL,
            message_id uuid UNIQUE NOT NULL, kind text NOT NULL, fact jsonb NOT NULL);
        CREATE INDEX IF NOT EXISTS by_event ON journal(tenant_id,event_id,seq);
        CREATE TABLE IF NOT EXISTS sales (
            tenant_id uuid, event_id uuid, capacity bigint, remaining bigint, sold bigint,
            scanned bigint, revenue bigint, PRIMARY KEY(tenant_id,event_id));
        CREATE TABLE IF NOT EXISTS checkpoints (
            tenant_id uuid, event_id uuid, last_seq bigint, PRIMARY KEY(tenant_id,event_id));
        GRANT USAGE ON SEQUENCE journal_seq_seq TO consumer_app;
        GRANT UPDATE ON sales, checkpoints TO consumer_app;
    """)
    protect(db, "sales", "checkpoints", "journal")


def rebuild_event(db, tenant, event):
    rows = db.execute("SELECT seq,kind,fact FROM journal WHERE tenant_id=%s AND event_id=%s "
                      "ORDER BY seq", (tenant, event)).fetchall()
    totals = project((kind, data) for _, kind, data in rows)
    db.execute("""
        INSERT INTO sales VALUES (%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(tenant_id,event_id) DO UPDATE SET
        capacity=excluded.capacity, remaining=excluded.remaining, sold=excluded.sold,
        scanned=excluded.scanned, revenue=excluded.revenue
    """, (tenant, event, *totals))
    db.execute("""INSERT INTO checkpoints VALUES (%s,%s,%s)
               ON CONFLICT(tenant_id,event_id) DO UPDATE SET last_seq=excluded.last_seq""",
               (tenant, event, rows[-1][0]))


def consume(db, message):
    data = dict(message["payload"])
    data.pop("buyer", None)
    data.pop("info", None)
    tenant, event = message["tenant_id"], data["event_id"]
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (event,))
    if db.execute("""INSERT INTO journal(tenant_id,event_id,message_id,kind,fact)
                  VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING seq""",
                  (tenant, event, message["event_id"], message["event_type"], Jsonb(data))).fetchone():
        rebuild_event(db, tenant, event)


def digest(db):
    rows = db.execute("SELECT * FROM sales ORDER BY tenant_id,event_id").fetchall()
    checkpoints = db.execute("SELECT * FROM checkpoints ORDER BY tenant_id,event_id").fetchall()
    return hashlib.sha256(json.dumps([rows, checkpoints], default=str).encode()).hexdigest()


def replay(db):
    db.execute("LOCK TABLE journal IN ACCESS EXCLUSIVE MODE")
    before = digest(db)
    db.execute("DROP TABLE sales, checkpoints")
    schema(db)
    for tenant, event in db.execute("SELECT DISTINCT tenant_id,event_id FROM journal").fetchall():
        rebuild_event(db, tenant, event)
    after = digest(db)
    print("Before", before, "After", after)
    if before != after:
        raise RuntimeError("Projection mismatch, rolling back")
