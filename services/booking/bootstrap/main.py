import os
import secrets
from datetime import datetime, timezone
from uuid import UUID

import httpx
import psycopg
from psycopg.types.json import Jsonb
from fastapi import Header, HTTPException
from opentelemetry.propagate import inject

from contracts.booking import HoldRequest, HoldReceipt
from contracts.catalog import Event
from libs.platform_common.telemetry import create_api
from libs.platform_common.tenant import tenant_scope
from ..adapters.inventory import PostgresInventory
from ..adapters.postgres import transaction
from ..application.holds import Offer, Unavailable, reserve
from .orders import router

app = create_api("booking")
app.include_router(router)


def published(event_id):
    headers = {}
    inject(headers)
    try:
        response = httpx.get(f"http://catalog:8000/events/{event_id}", headers=headers,
                             timeout=3, trust_env=False)
        if response.status_code == 404:
            raise HTTPException(404, "Event unavailable")
        response.raise_for_status()
        return Event.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "Catalog unavailable") from exc


@app.post("/holds", status_code=201, response_model=HoldReceipt)
def hold(data: HoldRequest, x_attendee_id: UUID = Header(), x_booking_key: str = Header()):
    key = os.getenv("BOOKING_INTERNAL_KEY")
    if not key or not secrets.compare_digest(key, x_booking_key):
        raise HTTPException(403, "Gateway credential required")
    event = published(data.event_id)
    if event.id != data.event_id or event.state != "published" or event.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(409, "Event unavailable")
    ticket = next((item for item in event.tickets if item.id == data.ticket_type_id), None)
    if ticket is None:
        raise HTTPException(404, "Unknown ticket type")
    offer = Offer(event.id, ticket.id, ticket.capacity, ticket.price_minor)
    try:
        with tenant_scope(event.tenant_id), psycopg.connect(connect_timeout=4) as db, transaction(db) as store:
            receipt = reserve(store, PostgresInventory(db), x_attendee_id, offer, data.quantity)
            info = event.model_dump(mode="json", include={"title", "city", "starts_at", "category"})
            info["ticket_name"] = ticket.name
            db.execute("UPDATE seat_holds SET event_info=%s WHERE order_id=%s",
                       (Jsonb(info), receipt["order_id"]))
            return receipt
    except Unavailable as exc:
        raise HTTPException(409, "Insufficient seats") from exc
    except psycopg.Error as exc:
        raise HTTPException(503, "Booking unavailable") from exc
