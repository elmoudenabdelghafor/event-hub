import os

import httpx
from .limits import limit
from fastapi import Request, APIRouter, Depends, HTTPException, Query
from typing import Annotated
from uuid import UUID
from contracts.catalog import Action, Details, Event, Listing, Search, Ticket
from contracts.booking import HoldRequest, HoldReceipt
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from contextlib import asynccontextmanager
import psycopg
from opentelemetry import propagate
from opentelemetry.trace import SpanKind

from libs.platform_common.telemetry import create_api
from libs.platform_common.tenant import tenant_id
from . import identity, registry
from .orders import router as order_routes


@asynccontextmanager
async def lifespan(app):
    if os.getenv("PGHOST"):
        await run_in_threadpool(registry.initialize)
    yield

app = create_api("gateway", lifespan=lifespan)
app.include_router(identity.router)
app.include_router(order_routes)
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": item["loc"], "type": item["type"]} for item in error.errors()
    ]})


@app.exception_handler(psycopg.Error)
async def database_error(request, error):
    return JSONResponse(status_code=503, content={"detail": "Registry unavailable"})


organizer = APIRouter(prefix="/api/tenant/events", dependencies=[
    Depends(identity.require("tenant_admin", "organizer_staff"))
])
moderator = APIRouter(prefix="/api/moderation/tenants/{tenant}/events",
                      dependencies=[Depends(identity.require("platform_admin"))])


@app.get("/api/events", response_model=Listing, response_model_exclude_none=True)
async def events(filters: Annotated[Search, Query()]):
    return await forward("GET", "/events", filters=filters)


@app.get("/api/events/{key}", response_model=Event)
async def public_detail(key: UUID):
    return await forward("GET", f"/events/{key}")


@organizer.get("", response_model=Listing)
async def organizer_events(filters: Annotated[Search, Query()]):
    return await forward("GET", "/tenant/events", tenant_id(), filters=filters)


@organizer.post("", status_code=201, response_model=Event)
async def create(data: Details):
    return await forward("POST", "/tenant/events", tenant_id(), data)


@organizer.get("/{key}", response_model=Event)
async def read(key: UUID):
    return await forward("GET", f"/tenant/events/{key}", tenant_id())


@organizer.put("/{key}", response_model=Event)
async def edit(key: UUID, data: Details):
    return await forward("PUT", f"/tenant/events/{key}", tenant_id(), data)


@organizer.delete("/{key}")
async def delete(key: UUID):
    return await forward("DELETE", f"/tenant/events/{key}", tenant_id())


@organizer.post("/{key}/tickets", status_code=201, response_model=Event)
async def ticket(key: UUID, data: Ticket):
    return await forward("POST", f"/tenant/events/{key}/tickets", tenant_id(), data)


@organizer.post("/{key}/cancel", response_model=Event)
async def cancel(key: UUID):
    return await forward("POST", f"/tenant/events/{key}/cancel", tenant_id())


@moderator.get("", response_model=Listing)
async def review(tenant: UUID, filters: Annotated[Search, Query()]):
    return await forward("GET", "/tenant/events", tenant, filters=filters)


@moderator.post("/{key}/{action}", response_model=Event)
async def moderate(tenant: UUID, key: UUID, action: Action):
    return await forward("POST", f"/moderation/events/{key}/{action}", tenant)


app.include_router(organizer)
app.include_router(moderator)


@app.post("/api/holds", status_code=201, response_model=HoldReceipt)
async def hold(request: Request, data: HoldRequest, user: identity.Principal = Depends(identity.require("attendee"))):
    await limit(user.subject, "buyer", 180)
    if os.getenv("REDIS_URL"):
        event = await public_detail(data.event_id)
        if isinstance(event, JSONResponse):
            return event
        tenant = UUID(event["tenant_id"])
        request.state.tenant = tenant
        await limit(tenant, "holds", 300)
        await limit(tenant, "seats", 10000, 86400, data.quantity)
    with app.state.tracer.start_as_current_span("POST booking /holds", kind=SpanKind.CLIENT):
        headers = {"X-Attendee-Id": str(user.subject),
                   "X-Booking-Key": os.environ["BOOKING_INTERNAL_KEY"]}
        propagate.inject(headers)
        try:
            async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
                response = await client.post("http://booking:8000/holds", headers=headers,
                                             json=data.model_dump(mode="json"))
                if response.status_code in (404, 409, 503):
                    return JSONResponse(response.json(), status_code=response.status_code)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Booking unavailable") from exc


async def forward(method, path, tenant=None, data=None, filters=None):
    headers = {}
    if tenant:
        headers = {"X-Tenant-Id": str(tenant), "X-Catalog-Key": os.environ["CATALOG_INTERNAL_KEY"]}
    params = filters.model_dump(mode="json", exclude_none=True) if filters else {}
    body = data.model_dump(mode="json") if data else None
    with app.state.tracer.start_as_current_span(
        f"{method} catalog /events", kind=SpanKind.CLIENT
    ):
        propagate.inject(headers)
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                response = await client.request(method, CATALOG_URL + path, headers=headers,
                                                params=params, json=body)
                if response.status_code in (404, 409, 422):
                    return JSONResponse(response.json(), status_code=response.status_code)
                response.raise_for_status()
                return response.json()
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "Catalog timed out") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(502, "Catalog unavailable") from exc
