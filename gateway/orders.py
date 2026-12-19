import os
import json
from fastapi import Header
from starlette.concurrency import run_in_threadpool
from libs.platform_common.tenant import tenant_scope
from libs.platform_common.consumer import internal
from . import provider, registry
from uuid import UUID
from typing import Literal
import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from opentelemetry.propagate import inject

from contracts.payment import PayRequest, Scan
from .identity import Principal, require

router = APIRouter(prefix="/api")
attendee = Depends(require("attendee"))


async def forward(user, method, path, data=None, service='booking'):
    headers = {"X-Booking-Key": os.environ["BOOKING_INTERNAL_KEY"]}
    if service != "booking":
        headers = {"X-Ops-Key": os.environ["OPS_INTERNAL_KEY"]}
    if user.tenant:
        headers["X-Tenant-Id"] = str(user.tenant)
    else:
        headers["X-Attendee-Id"] = str(user.subject)
    inject(headers)
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            result = await client.request(method, f"http://{service}:8000" + path,
                                          headers=headers, json=data.model_dump() if data else None)
            if result.status_code >= 500:
                raise HTTPException(503, f"{service} unavailable")
            private = {"Cache-Control": "private, no-store"}
            if result.is_success and path.endswith(".pdf"):
                return Response(result.content, media_type="application/pdf", headers=private)
            return JSONResponse(result.json(), status_code=result.status_code, headers=private)
    except httpx.HTTPError as exc:
        raise HTTPException(503, f"{service} unavailable") from exc


@router.get("/orders")
async def orders(user: Principal = attendee):
    return await forward(user, "GET", "/orders")


@router.get("/tenant/sales")
async def sales(user: Principal = Depends(require("tenant_admin", "organizer_staff"))):
    return await forward(user, "GET", "/sales", service="reporting")


@router.get("/notifications")
async def messages(user: Principal = attendee):
    return await forward(user, "GET", "/messages", service="notification")


def settings(tenant):
    with tenant_scope(tenant), registry.transaction() as db:
        row = db.execute("SELECT config FROM tenants WHERE id=%s", (tenant,)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown organizer")
        return registry.Settings.model_validate(row[0])


@router.get("/internal/delivery/{tenant}", dependencies=[Depends(internal)], include_in_schema=False)
def delivery(tenant: UUID, x_buyer: UUID | None = Header(None)):
    config = settings(tenant)
    email = provider.email(x_buyer) if x_buyer and "email" in config.channels else None
    return {"channels": config.channels, "email": email}


@router.post("/orders/{key}/pay", status_code=202)
async def pay(key: UUID, data: PayRequest, user: Principal = attendee):
    return await forward(user, "POST", f"/orders/{key}/pay", data)


@router.get("/orders/{key}")
async def status(key: UUID, user: Principal = attendee):
    response = await forward(user, "GET", f"/orders/{key}")
    if response.status_code != 200:
        return response
    receipt = json.loads(response.body)
    config = await run_in_threadpool(settings, UUID(receipt["tenant_id"]))
    receipt["refund_policy"] = config.refund_policy
    return JSONResponse(receipt, headers={"Cache-Control": "private, no-store"})


@router.post("/orders/{key}/cancel", status_code=202)
async def cancel(key: UUID, expected: Literal["full", "partial", "none"] | None = None, user: Principal = attendee):
    response = await status(key, user)
    if response.status_code != 200:
        return response
    policy = json.loads(response.body)["refund_policy"]
    if expected and expected != policy:
        raise HTTPException(409, "Refund policy changed. Review the new terms.")
    return await forward(user, "POST", f"/orders/{key}/cancel?policy={policy}")


@router.get("/orders/{key}/tickets/{ticket}.pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
async def pdf(key: UUID, ticket: UUID, user: Principal = attendee):
    return await forward(user, "GET", f"/orders/{key}/tickets/{ticket}.pdf")


@router.post("/check-in")
async def scan(data: Scan, user: Principal = Depends(require("tenant_admin", "organizer_staff"))):
    return await forward(user, "POST", "/check-in", data)
