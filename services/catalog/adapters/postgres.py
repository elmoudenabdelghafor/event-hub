from contextlib import contextmanager

import psycopg
from psycopg.types.json import Jsonb

from libs.platform_common.events import EventEnvelope
from libs.platform_common.outbox import enqueue
from libs.platform_common.tenant import tenant_scope


@contextmanager
def repository(tenant=None):
    with psycopg.connect(connect_timeout=3) as db:
        if tenant is None:
            yield Postgres(db)
        else:
            with tenant_scope(tenant):
                db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
                yield Postgres(db)


class Postgres:
    def __init__(self, db):
        self.db = db

    def insert(self, event):
        self.db.execute("INSERT INTO events(id,tenant_id,state,starts_at,data) "
                        "VALUES (%s,%s,%s,%s,%s)", (event["id"], event["tenant_id"],
                        event["state"], event["starts_at"], Jsonb(event)))

    def save(self, event):
        self.db.execute("UPDATE events SET state=%s,starts_at=%s,data=%s WHERE id=%s",
                        (event["state"], event["starts_at"], Jsonb(event), event["id"]))

    def delete(self, key):
        self.db.execute("DELETE FROM events WHERE id=%s", (key,))

    def load(self, key, *, lock):
        query = "SELECT data FROM events WHERE id=%s"
        row = self.db.execute(query + (" FOR UPDATE" if lock else ""), (key,)).fetchone()
        return row[0] if row else None

    def search(self, filters):
        terms, args = [], []
        for field, expression in {
            "q": "keywords @@ websearch_to_tsquery('simple', %s)",
            "day": "(starts_at AT TIME ZONE 'UTC')::date = %s",
            "category": "lower(data->>'category') = lower(%s)",
            "city": "lower(data->>'city') = lower(%s)",
        }.items():
            if filters.get(field):
                terms.append(expression)
                args.append(filters[field])
        where = " WHERE " + " AND ".join(terms) if terms else ""
        rows = self.db.execute("SELECT data FROM events" + where +
                               " ORDER BY starts_at, id LIMIT %s OFFSET %s",
                               (*args, filters["limit"], filters["offset"]))
        return [row[0] for row in rows]

    def emit(self, kind, payload):
        enqueue(self.db, EventEnvelope(event_type=kind, version=1, payload=payload))
