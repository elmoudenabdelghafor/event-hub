import os
from uuid import UUID
import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from opentelemetry.propagate import inject

from contracts.payment import PayRequest, Scan
from .identity import Principal, require

router = APIRouter(prefix="/api")
attendee = Depends(require("attendee"))


async def forward(user, method, path, data=None):
    headers = {"X-Booking-Key": os.environ["BOOKING_INTERNAL_KEY"]}
    if user.tenant:
        headers["X-Tenant-Id"] = str(user.tenant)
    else:
        headers["X-Attendee-Id"] = str(user.subject)
    inject(headers)
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            result = await client.request(method, "http://booking:8000" + path,
                                          headers=headers, json=data.model_dump() if data else None)
            if result.status_code >= 500:
                raise HTTPException(503, "Booking unavailable")
            private = {"Cache-Control": "private, no-store"}
            if result.is_success and path.endswith(".pdf"):
                return Response(result.content, media_type="application/pdf", headers=private)
            return JSONResponse(result.json(), status_code=result.status_code, headers=private)
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Booking unavailable") from exc


@router.get("/orders")
async def orders(user: Principal = attendee):
    return await forward(user, "GET", "/orders")


@router.get("/tenant/sales")
async def sales(user: Principal = Depends(require("tenant_admin", "organizer_staff"))):
    return await forward(user, "GET", "/sales")


@router.post("/orders/{key}/pay", status_code=202)
async def pay(key: UUID, data: PayRequest, user: Principal = attendee):
    return await forward(user, "POST", f"/orders/{key}/pay", data)


@router.get("/orders/{key}")
async def status(key: UUID, user: Principal = attendee):
    return await forward(user, "GET", f"/orders/{key}")


@router.get("/orders/{key}/tickets/{ticket}.pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
async def pdf(key: UUID, ticket: UUID, user: Principal = attendee):
    return await forward(user, "GET", f"/orders/{key}/tickets/{ticket}.pdf")


@router.post("/check-in")
async def scan(data: Scan, user: Principal = Depends(require("tenant_admin", "organizer_staff"))):
    return await forward(user, "POST", "/check-in", data)
