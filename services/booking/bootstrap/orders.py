import os
import secrets
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Response
import psycopg

from contracts.payment import PayRequest, Scan
from libs.platform_common.tenant import tenant_scope
from libs.platform_common.tickets import artifact, sign, verify, ticket_keys
from ..adapters.checkout import InvalidCheckout, begin, locked
from ..adapters.cancellation import cancel
from ..adapters.postgres import transaction
from ..adapters.dashboard import history, sales
from ..application.streams import replay, VersionConflict
from ..domain.aggregates import Ticket, TicketCheckedIn
from ..domain.saga import Issued, Failed, label


def internal(x_booking_key: str = Header()):
    if not secrets.compare_digest(x_booking_key, os.environ["BOOKING_INTERNAL_KEY"]):
        raise HTTPException(403, "Gateway credential required")


router = APIRouter(dependencies=[Depends(internal)])


def owned(key, attendee, mode=None, policy=None):
    with psycopg.connect(autocommit=True) as db:
        scope = db.execute("SELECT order_scope(%s,%s)", (key, attendee)).fetchone()[0]
        if not scope:
            raise HTTPException(404, "Order unavailable")
        with tenant_scope(scope), transaction(db) as store:
            try:
                stream = begin(store, key, mode) if mode else replay(key, store.load(key))
            except InvalidCheckout as exc:
                raise HTTPException(409, "Order expired or payment request differs") from exc
            order = stream.state
            if order.details.attendee_id != attendee:
                raise HTTPException(404, "Order unavailable")
            if policy:
                try:
                    cancel(store, key, policy)
                except InvalidCheckout as exc:
                    raise HTTPException(409, "Order cannot be cancelled") from exc
                order = replay(key, store.load(key)).state
            result = dict(tenant_id=scope, order_id=key, status=label(order), total_minor=order.total_minor,
                          currency=order.details.currency, tickets=[])
            info, deadline, quantity, event = db.execute("""
                SELECT h.event_info,h.expires_at,h.quantity,i.event_id
                FROM seat_holds h JOIN inventory i USING (tenant_id,ticket_type_id)
                WHERE h.order_id=%s
            """, (key,)).fetchone()
            result.update(event_info=info, expires_at=deadline, quantity=quantity, event_id=event)
            if order.cancellation:
                result.update(reason=order.cancellation.reason, seats_released=True)
            if isinstance(order.phase, Failed):
                result.update(refund_minor=order.phase.refund_minor)
                result.update(reason=order.phase.reason, seats_released=True)
            if isinstance(order.phase, Issued):
                result["tickets"] = [{"id": ticket, "code": sign(scope, ticket),
                                      "used": bool(replay(ticket, store.load(ticket)).state.check_in)}
                                     for ticket in ticket_keys(key, order.details.quantity)]
            return scope, result


@router.post("/orders/{key}/cancel", status_code=202)
def cancel_order(key: UUID, policy: Literal["full", "partial", "none"], x_attendee_id: UUID = Header()):
    return owned(key, x_attendee_id, policy=policy)[1]


@router.get("/orders")
def orders(x_attendee_id: UUID = Header()):
    return history(x_attendee_id)


@router.get("/sales")
def stats(x_tenant_id: UUID = Header()):
    return sales(x_tenant_id)


@router.post("/orders/{key}/pay", status_code=202)
def pay(key: UUID, data: PayRequest, x_attendee_id: UUID = Header()):
    return owned(key, x_attendee_id, data.mode)[1]


@router.get("/orders/{key}")
def read(key: UUID, x_attendee_id: UUID = Header()):
    return owned(key, x_attendee_id)[1]


@router.get("/orders/{key}/tickets/{ticket}.pdf")
def download(key: UUID, ticket: UUID, x_attendee_id: UUID = Header()):
    scope, receipt = owned(key, x_attendee_id)
    if ticket not in [item["id"] for item in receipt["tickets"]]:
        raise HTTPException(404, "Ticket unavailable")
    return Response(artifact(scope, ticket), media_type="application/pdf")


@router.post("/check-in")
def check_in(data: Scan, x_tenant_id: UUID = Header()):
    try:
        key = verify(x_tenant_id, data.code)
    except ValueError as exc:
        raise HTTPException(400, "Invalid ticket signature") from exc
    with tenant_scope(x_tenant_id), psycopg.connect() as db, transaction(db) as store:
        stream = replay(key, store.load(key))
        if not isinstance(stream.state, Ticket):
            raise HTTPException(404, "Unknown ticket")
        parent, _, _ = locked(store, stream.state.issuance.order_id)
        if not isinstance(parent.state.phase, Issued):
            raise HTTPException(409, "Ticket cancelled")
        if stream.state.check_in:
            raise HTTPException(409, "Already checked in")
        try:
            store.append(key, stream.version, [TicketCheckedIn(uuid4())])
        except VersionConflict as exc:
            raise HTTPException(409, "Already checked in") from exc
        return {"ticket_id": key, "checked_in": True}
