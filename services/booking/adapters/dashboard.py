import psycopg
from psycopg.rows import dict_row
from libs.platform_common.tenant import tenant_scope
from .postgres import transaction


def history(buyer):
    with psycopg.connect(row_factory=dict_row) as db:
        return db.execute("SELECT * FROM buyer_orders(%s)", (buyer,)).fetchall()


def sales(tenant):
    with tenant_scope(tenant), psycopg.connect() as db, transaction(db):
        rows = db.execute("""
            SELECT i.event_id, count(*) AS sold,
                sum(CASE WHEN o.schema_version=1 THEN (o.payload->>'unit_price_mad')::bigint * 100
                    ELSE (o.payload->>'unit_price_minor')::bigint END)::bigint AS revenue,
                count(c.event_id) AS scanned
            FROM booking_events t
            JOIN booking_events o ON o.stream_id=(t.payload->>'order_id')::uuid AND o.position=1
            JOIN inventory i ON i.ticket_type_id=(t.payload->>'ticket_type_id')::uuid
            LEFT JOIN booking_events c ON c.stream_id=t.stream_id AND c.kind='TicketCheckedIn'
            WHERE t.kind='TicketIssued'
            GROUP BY i.event_id
        """).fetchall()
        return [{"event_id": key, "sold": sold, "revenue": revenue, "scanned": scanned}
                for key, sold, revenue, scanned in rows]
