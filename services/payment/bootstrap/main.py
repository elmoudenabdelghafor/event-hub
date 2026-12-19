import os
import secrets
from typing import Literal
from uuid import UUID

from fastapi import Header, HTTPException
from contracts.payment import Charge
from libs.platform_common.telemetry import create_api
from libs.platform_common.tenant import tenant_scope
from ..domain.attempt import Attempt
from ..application.charge import process
from ..adapters.ledger import Conflict, PostgresLedger
from ..adapters.simulator import Simulator

app = create_api("payment")


@app.post("/payments/{order}/{operation}")
def payment(order: UUID, operation: Literal["charge", "reverse"], body: Charge,
            idempotency_key: UUID = Header(), x_payment_key: str = Header(),
            x_tenant_id: UUID = Header()):
    if not secrets.compare_digest(x_payment_key, os.environ["PAYMENT_INTERNAL_KEY"]):
        raise HTTPException(403, "Service credential required")
    if idempotency_key != order:
        raise HTTPException(409, "Invalid payment key")
    if body.refund_minor is not None and (operation != "reverse" or body.refund_minor > body.amount_minor):
        raise HTTPException(422, "Invalid refund amount")
    try:
        with tenant_scope(x_tenant_id):
            status = process(PostgresLedger(), Simulator(),
                             Attempt(order, body.amount_minor, body.mode, body.refund_minor),
                             operation == "reverse")
    except Conflict as exc:
        raise HTTPException(409, "Payment key already used") from exc
    if status == "error":
        raise HTTPException(503, "Simulated payment outage")
    return {"status": status}
