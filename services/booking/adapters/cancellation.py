"""Serialize cancellation with issuance, expiry and admission."""
from libs.platform_common.tickets import ticket_keys
from ..application.streams import commit, replay
from ..domain.aggregates import OrderCancelled
from ..domain.refunds import POLICIES
from ..domain.saga import Held, Issued, Pending, Paid, Failed, Reversing, CompensationRequested
from .checkout import InvalidCheckout, locked, release


def cancel(store, key, policy=None):
    organizer = policy is None
    stream, expired, _ = locked(store, key)
    order = stream.state
    phase = order.phase
    if order.cancellation or isinstance(phase, (Reversing, Failed)):
        return
    reason = "Event cancelled" if organizer else "Cancelled by attendee"
    if order.expired:
        raise InvalidCheckout
    if isinstance(phase, Held):
        if expired and not organizer:
            raise InvalidCheckout
        release(store, key)
        commit(store, key, stream.version, OrderCancelled(reason))
        return
    if organizer and isinstance(phase, (Pending, Paid, Issued)):
        amount = order.total_minor
    elif isinstance(phase, Issued) and policy in POLICIES:
        if not store.db.execute("""
            SELECT 1 FROM seat_holds WHERE order_id=%s
            AND (event_info->>'starts_at')::timestamptz > clock_timestamp()
        """, (key,)).fetchone():
            raise InvalidCheckout
        if any(replay(t, store.load(t)).state.check_in
               for t in ticket_keys(key, order.details.quantity)):
            raise InvalidCheckout
        amount = POLICIES[policy](order.total_minor)
    else:
        raise InvalidCheckout
    commit(store, key, stream.version, CompensationRequested(reason, amount))


def cancel_event(store, event):
    db = store.db
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (str(event),))
    if not db.execute("INSERT INTO cancelled_events VALUES (%s,%s) ON CONFLICT DO NOTHING "
                      "RETURNING event_id", (store.scope, event)).fetchone():
        return
    rows = db.execute("""
        SELECT order_id FROM seat_holds JOIN inventory USING(tenant_id,ticket_type_id)
        WHERE event_id=%s AND released_at IS NULL ORDER BY order_id FOR UPDATE OF seat_holds
    """, (event,)).fetchall()
    for (key,) in rows:
        cancel(store, key)
