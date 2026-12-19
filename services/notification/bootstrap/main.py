from uuid import UUID
from fastapi import Depends, Header
from contextlib import asynccontextmanager
import psycopg
from psycopg.rows import dict_row
from libs.platform_common.consumer import start, internal
from libs.platform_common.telemetry import create_api
from ..adapters.delivery import consume, tick


@asynccontextmanager
async def lifespan(app):
    start("notification.events", consume, app.state.tracer, tick)
    yield


app = create_api("notification", lifespan=lifespan)


@app.get("/messages", dependencies=[Depends(internal)])
def messages(x_attendee_id: UUID = Header()):
    with psycopg.connect(row_factory=dict_row) as db:
        return db.execute("SELECT * FROM inbox(%s)", (x_attendee_id,)).fetchall()
