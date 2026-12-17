import os

import httpx
from fastapi import HTTPException
from opentelemetry import propagate
from opentelemetry.trace import SpanKind

from libs.platform_common.telemetry import create_api

app = create_api("gateway")
CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")


@app.get("/api/events")
async def events():
    with app.state.tracer.start_as_current_span(
        "GET catalog /events", kind=SpanKind.CLIENT
    ):
        headers = {}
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
