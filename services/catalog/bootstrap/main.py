import os
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from contracts.catalog import Action, Details, Event, Listing, Search, Ticket
from libs.platform_common.telemetry import create_api
from ..adapters.postgres import repository
from ..application.catalog import Catalog, Missing
from ..domain.event import Conflict

app = create_api("catalog")


def internal(x_tenant_id: UUID = Header(), x_catalog_key: str = Header()):
    key = os.getenv("CATALOG_INTERNAL_KEY")
    if not key or not secrets.compare_digest(key, x_catalog_key):
        raise HTTPException(403, "Gateway credential required")
    return x_tenant_id


Tenant = Annotated[UUID, Depends(internal)]


@app.exception_handler(Missing)
async def missing(request, exc):
    return JSONResponse({"detail": "Event not found"}, status_code=404)


@app.exception_handler(Conflict)
async def conflict(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.get("/events", response_model=Listing, response_model_exclude_none=True)
def browse(filters: Annotated[Search, Query()]):
    with repository() as repo:
        return {"events": repo.search(filters.model_dump())}


@app.get("/events/{key}", response_model=Event)
def detail(key: UUID):
    with repository() as repo:
        return Catalog(repo).get(key)


@app.get("/tenant/events", response_model=Listing)
def organizer(tenant: Tenant, filters: Annotated[Search, Query()]):
    with repository(tenant) as repo:
        return {"events": repo.search(filters.model_dump()), "tenant_id": tenant}


@app.post("/tenant/events", status_code=201, response_model=Event)
def create(tenant: Tenant, data: Details):
    with repository(tenant) as repo:
        return Catalog(repo).create(tenant, data.model_dump(mode="json"))


@app.get("/tenant/events/{key}", response_model=Event)
def read(tenant: Tenant, key: UUID):
    with repository(tenant) as repo:
        return Catalog(repo).get(key)


def change(tenant, key, action, data=None):
    with repository(tenant) as repo:
        return Catalog(repo).change(key, action, data)


@app.put("/tenant/events/{key}", response_model=Event)
def edit(tenant: Tenant, key: UUID, data: Details):
    return change(tenant, key, "edit", data.model_dump(mode="json"))


@app.delete("/tenant/events/{key}")
def delete(tenant: Tenant, key: UUID):
    return change(tenant, key, "delete")


@app.post("/tenant/events/{key}/tickets", status_code=201, response_model=Event)
def ticket(tenant: Tenant, key: UUID, data: Ticket):
    return change(tenant, key, "ticket", data.model_dump())


@app.post("/tenant/events/{key}/cancel", response_model=Event)
def cancel(tenant: Tenant, key: UUID):
    return change(tenant, key, "cancel")


@app.post("/moderation/events/{key}/{action}", response_model=Event)
def moderate(tenant: Tenant, key: UUID, action: Action):
    return change(tenant, key, action)
