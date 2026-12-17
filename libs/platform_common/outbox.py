"""PostgreSQL adapter helper. The caller owns the transaction and commit."""
import json

from opentelemetry.propagate import inject

from .events import EventEnvelope
from .tenant import tenant_id


def enqueue(connection, event: EventEnvelope) -> None:
    if connection.info.transaction_status.name != "INTRANS":
        raise RuntimeError("An active PostgreSQL transaction is required")
    if event.tenant_id != tenant_id():
        raise ValueError("Tenant mismatch")
    headers = {}
    inject(headers)
    connection.execute(
        """INSERT INTO outbox (event_id, tenant_id, envelope, headers)
           VALUES (%s, %s, %s::jsonb, %s::jsonb)""",
        (event.event_id, event.tenant_id, event.model_dump_json(), json.dumps(headers)),
    )
