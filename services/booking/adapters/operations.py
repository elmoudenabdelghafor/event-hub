"""Confirm facts before marking the source outbox or acknowledging Catalog."""
import json
from uuid import UUID

import pika
from libs.platform_common.tenant import tenant_scope
from .cancellation import cancel_event
from .postgres import transaction

EXCHANGE = "eventhub.operations"
FACTS = ["SeatsHeld", "HoldExpired", "TicketsIssued", "SeatsReleased",
         "OrderCancelled", "TicketCheckedIn"]


def prepare(channel):
    channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
    channel.queue_declare("booking.catalog", durable=True)
    for queue, keys in [("reporting.events", ["#"]),
                        ("notification.events", ["TicketsIssued", "SeatsReleased", "OrderCancelled"])]:
        channel.queue_declare(queue, durable=True)
        for key in keys:
            channel.queue_bind(queue, EXCHANGE, key)


def publish(channel, message, headers):
    channel.basic_publish(EXCHANGE, message["event_type"], json.dumps(message).encode(),
                          properties=pika.BasicProperties(headers=headers, delivery_mode=2,
                                                          message_id=message["event_id"]),
                          mandatory=True)


def enrich(db, message):
    payload = message["payload"]
    key = UUID(payload["stream_id"])
    if message["event_type"] == "TicketCheckedIn":
        key = db.execute("SELECT (payload->>'order_id')::uuid FROM booking_events "
                         "WHERE stream_id=%s AND kind='TicketIssued'", (key,)).fetchone()[0]
    row = db.execute("""
        SELECT i.event_id, i.ticket_type_id, i.capacity, h.event_info, h.quantity,
               e.payload->>'attendee_id', coalesce((e.payload->>'unit_price_minor')::bigint,
               (e.payload->>'unit_price_mad')::bigint*100),
               EXISTS(SELECT 1 FROM booking_events WHERE stream_id=h.order_id AND kind='TicketsIssued')
        FROM seat_holds h JOIN inventory i USING(tenant_id,ticket_type_id)
        JOIN booking_events e ON e.stream_id=h.order_id AND e.kind='OrderCreated'
        WHERE h.order_id=%s
    """, (key,)).fetchone()
    if not row:
        return False
    event, ticket, capacity, info, quantity, buyer, price, issued = row
    payload.update(event_id=str(event), ticket_type=str(ticket), capacity=capacity,
                   order_id=str(key), quantity=quantity, amount=quantity*price,
                   buyer=buyer, info=info or {}, issued=issued)
    return True


def relay(db, channel):
    method, props, body = channel.basic_get("booking.catalog")
    if method:
        message = json.loads(body)
        if message["event_type"] == "EventCancelled":
            with tenant_scope(UUID(message["tenant_id"])), transaction(db) as store:
                cancel_event(store, UUID(message["payload"]["event_id"]))
        if message["event_type"] in ("EventPublished", "EventCancelled"):
            publish(channel, message, props.headers or {})
        channel.basic_ack(method.delivery_tag)
    busy = bool(method)
    for (scope,) in db.execute("SELECT * FROM fact_tenants()").fetchall():
        with tenant_scope(scope), transaction(db):
            rows = db.execute("""
                SELECT event_id,envelope,headers FROM outbox WHERE published_at IS NULL
                AND envelope->>'event_type'=ANY(%s) ORDER BY created_at LIMIT 40
                FOR UPDATE SKIP LOCKED
            """, (FACTS,)).fetchall()
            for key, message, headers in rows:
                busy = True
                if enrich(db, message):
                    publish(channel, message, headers)
                db.execute("UPDATE outbox SET published_at=now() WHERE event_id=%s", (key,))
    return busy
