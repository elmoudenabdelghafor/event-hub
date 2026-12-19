"""Serialize checkout, expiry and issuance using the same hold row."""
from uuid import UUID

from libs.platform_common.tenant import tenant_id
from libs.platform_common.tickets import ticket_keys
from ..application.streams import commit, replay
from ..application.checkout import charge, reverse
from ..domain.aggregates import TicketIssued
from ..domain.saga import (Held, Pending, Paid, Reversing, PaymentPending,
                           CompensationRequested, TicketsIssued, PaymentSucceeded)


class InvalidCheckout(Exception):
    pass


def locked(store, order):
    row = store.db.execute("""
        SELECT expires_at<=clock_timestamp(), issuance_deadline<=clock_timestamp()
        FROM seat_holds WHERE tenant_id=%s AND order_id=%s FOR UPDATE
    """, (tenant_id(), order)).fetchone()
    if not row:
        raise InvalidCheckout
    return replay(order, store.load(order)), *row


def begin(store, key, mode):
    stream, expired, _ = locked(store, key)
    if getattr(stream.state.phase, "mode", None) == mode:
        return stream
    if stream.state.cancellation or expired or stream.state.expired or not isinstance(stream.state.phase, Held):
        raise InvalidCheckout
    store.db.execute("""
        UPDATE seat_holds SET checkout=true, issuance_deadline=expires_at
        WHERE tenant_id=%s AND order_id=%s
    """, (tenant_id(), key))
    return commit(store, key, stream.version, PaymentPending(mode))


def deadline(store, key, start=False):
    store.db.execute("""
        UPDATE seat_holds SET issuance_deadline=CASE WHEN %s THEN
        clock_timestamp()+interval '2 minutes' ELSE NULL END
        WHERE tenant_id=%s AND order_id=%s
    """, (start, tenant_id(), key))


def compensate(store, stream, reason):
    deadline(store, stream.key)
    commit(store, stream.key, stream.version, CompensationRequested(reason))


def advance(store, message, payments, publish):
    key = UUID(message["payload"]["stream_id"])
    stream, expired, overdue = locked(store, key)
    order = stream.state
    kind = message["event_type"]
    if isinstance(order.phase, Pending) and kind == "PaymentPending":
        if expired:
            return compensate(store, stream, "expired")
        event = charge(order, payments)
        if locked(store, key)[1]:
            return compensate(store, stream, "expired")
        deadline(store, key, isinstance(event, PaymentSucceeded))
        commit(store, key, stream.version, event)
    elif isinstance(order.phase, Reversing) and kind == "CompensationRequested":
        event = reverse(order, payments)
        release(store, key)
        commit(store, key, stream.version, event)
    elif isinstance(order.phase, Paid) and kind == "PaymentSucceeded":
        if overdue:
            return compensate(store, stream, "issuance timeout")
        publish(message)


def finish(store, result):
    key = UUID(result["payload"]["stream_id"])
    stream, _, overdue = locked(store, key)
    if not isinstance(stream.state.phase, Paid):
        return
    cause = store.db.execute("""
        SELECT event_id FROM booking_events WHERE stream_id=%s AND position=%s
    """, (key, stream.version)).fetchone()[0]
    if str(cause) != result["payload"]["cause"]:
        return
    if overdue or result["event_type"] == "GenerationFailed":
        return compensate(store, stream, "ticket generation failed")
    if result["event_type"] != "TicketsGenerated":
        raise InvalidCheckout
    details = stream.state.details
    for ticket in ticket_keys(key, details.quantity):
        commit(store, ticket, 0, TicketIssued(key, details.ticket_type_id))
    deadline(store, key)
    commit(store, key, stream.version, TicketsIssued())


def recover(store):
    rows = store.db.execute("""
        SELECT order_id FROM seat_holds WHERE issuance_deadline<=now()
        LIMIT 20 FOR UPDATE SKIP LOCKED
    """).fetchall()
    for (key,) in rows:
        stream, _, overdue = locked(store, key)
        if overdue and isinstance(stream.state.phase, (Pending, Paid)):
            compensate(store, stream, "checkout deadline elapsed")


def release(store, key):
    row = store.db.execute("""
        UPDATE seat_holds SET released_at=now(), issuance_deadline=NULL
        WHERE tenant_id=%s AND order_id=%s AND released_at IS NULL
        RETURNING quantity,ticket_type_id
    """, (tenant_id(), key)).fetchone()
    if not row:
        raise InvalidCheckout
    store.db.execute("""
        UPDATE inventory SET available=available+%s
        WHERE tenant_id=%s AND ticket_type_id=%s
    """, (row[0], tenant_id(), row[1]))
