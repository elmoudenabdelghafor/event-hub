import os

import httpx
from fastapi import Depends, HTTPException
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


@asynccontextmanager
async def lifespan(app):
    if os.getenv("PGHOST"):
        await run_in_threadpool(registry.initialize)
    yield

app = create_api("gateway", lifespan=lifespan)
app.include_router(identity.router)
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": item["loc"], "type": item["type"]} for item in error.errors()
    ]})


@app.exception_handler(psycopg.Error)
async def database_error(request, error):
    return JSONResponse(status_code=503, content={"detail": "Registry unavailable"})


@app.get("/api/events")
async def events():
    return await catalog_events({})


@app.get("/api/tenant/events", dependencies=[
    Depends(identity.require("tenant_admin", "organizer_staff"))
])
async def organizer_events():
    return await catalog_events({"X-Tenant-Id": str(tenant_id())})


async def catalog_events(headers):
    with app.state.tracer.start_as_current_span(
        "GET catalog /events", kind=SpanKind.CLIENT
    ):
        propagate.inject(headers)
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                response = await client.get(f"{CATALOG_URL}/events", headers=headers)
                response.raise_for_status()
                return response.json()
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "Catalog timed out") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(502, "Catalog unavailable") from exc
