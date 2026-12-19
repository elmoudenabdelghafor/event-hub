from libs.platform_common.tenant import tenant_id
from ..application.holds import Unavailable


class PostgresInventory:
    def __init__(self, db):
        self.db = db

    def allocate(self, order, offer, quantity):
        scope = tenant_id()
        key = offer.ticket_type_id
        self.db.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))",
                        (str(offer.event_id),))
        if self.db.execute("SELECT 1 FROM cancelled_events WHERE event_id=%s",
                           (offer.event_id,)).fetchone():
            raise Unavailable
        self.db.execute("""
            INSERT INTO inventory(tenant_id,ticket_type_id,event_id,capacity,available)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, (scope, key, offer.event_id, offer.capacity, offer.capacity))
        result = self.db.execute("""
            UPDATE inventory SET available=available-%s
            WHERE tenant_id=%s AND ticket_type_id=%s AND event_id=%s
              AND capacity=%s AND available >= %s RETURNING available
        """, (quantity, scope, key, offer.event_id, offer.capacity, quantity))
        if result.fetchone() is None:
            raise Unavailable
        return self.db.execute("""
            INSERT INTO seat_holds(tenant_id,order_id,ticket_type_id,quantity)
            VALUES (%s,%s,%s,%s) RETURNING expires_at
        """, (scope, order, key, quantity)).fetchone()[0]

    def release_due(self):
        rows = self.db.execute("""
            SELECT order_id,ticket_type_id,quantity FROM seat_holds
            WHERE tenant_id=%s AND released_at IS NULL AND NOT checkout AND expires_at<=now()
            ORDER BY ticket_type_id, order_id LIMIT 100 FOR UPDATE SKIP LOCKED
        """, (tenant_id(),)).fetchall()
        for order, key, quantity in rows:
            self.db.execute("""
                UPDATE inventory SET available=available+%s
                WHERE tenant_id=%s AND ticket_type_id=%s
            """, (quantity, tenant_id(), key))
            self.db.execute("""
                UPDATE seat_holds SET released_at=now() WHERE tenant_id=%s AND order_id=%s
            """, (tenant_id(), order))
        return [row[0] for row in rows]
