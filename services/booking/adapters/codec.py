"""Stable wire names and schema upgrades, independent of stream positions."""
from dataclasses import asdict
from uuid import UUID
from ..domain.saga import (PaymentPending, PaymentSucceeded, CompensationRequested,
                           SeatsReleased, TicketsIssued)

from ..domain.aggregates import (OrderCreated, OrderCancelled, TicketIssued, TicketCheckedIn,
                                 SeatsHeld, HoldExpired)

SCHEMAS = {
    "PaymentPending": (1, PaymentPending),
    "PaymentSucceeded": (1, PaymentSucceeded),
    "CompensationRequested": (1, CompensationRequested),
    "SeatsReleased": (1, SeatsReleased),
    "TicketsIssued": (1, TicketsIssued),
    "SeatsHeld": (1, SeatsHeld),
    "HoldExpired": (1, HoldExpired),
    "OrderCreated": (2, OrderCreated),
    "OrderCancelled": (1, OrderCancelled),
    "TicketIssued": (1, TicketIssued),
    "TicketCheckedIn": (1, TicketCheckedIn),
}


def encode(event):
    for name, (version, cls) in SCHEMAS.items():
        if type(event) is cls:
            data = {k: str(v) if isinstance(v, UUID) else v for k, v in asdict(event).items()}
            return name, version, data
    raise ValueError("Unknown event")


def decode(name, version, data):
    data = dict(data)
    if name == "OrderCreated" and version == 1:
        # Original single-currency orders stored integer Moroccan dirhams.
        amount = data.pop("unit_price_mad")
        if type(amount) is not int:
            raise ValueError("Expected integer dirhams")
        data.update(unit_price_minor=amount * 100, currency="MAD")
        version = 2
    if name not in SCHEMAS or SCHEMAS[name][0] != version:
        raise ValueError(f"Unsupported event schema {name} v{version}")
    for field in data:
        if field.endswith("_id"):
            data[field] = UUID(data[field])
    return SCHEMAS[name][1](**data)
