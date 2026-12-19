from uuid import UUID
from fastapi import Depends, Header
from contextlib import asynccontextmanager
import psycopg
from psycopg.rows import dict_row
from libs.platform_common.consumer import scoped, start, internal
from libs.platform_common.telemetry import create_api
from ..adapters.projections import consume


@asynccontextmanager
async def lifespan(app):
    start("reporting.events", consume, app.state.tracer)
    yield


app = create_api("reporting", lifespan=lifespan)


@app.get("/sales", dependencies=[Depends(internal)])
def sales(x_tenant_id: UUID = Header()):
    with psycopg.connect(row_factory=dict_row) as db, scoped(db, x_tenant_id):
        return db.execute("SELECT event_id,capacity,remaining,sold,scanned,revenue "
                          "FROM sales ORDER BY event_id").fetchall()
