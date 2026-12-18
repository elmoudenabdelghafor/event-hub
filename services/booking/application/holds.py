from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID, uuid4

from ..domain.aggregates import OrderCreated, SeatsHeld, HoldExpired
from .streams import EventStore, commit, replay


class Unavailable(Exception):
    pass


@dataclass(frozen=True)
class Offer:
    event_id: UUID
    ticket_type_id: UUID
    capacity: int
    price_minor: int


class Inventory(Protocol):
    def allocate(self, order: UUID, offer: Offer, quantity: int) -> datetime: ...
    def release_due(self) -> list[UUID]: ...


def reserve(store: EventStore, inventory: Inventory, attendee: UUID, offer: Offer, quantity: int):
    created = OrderCreated(attendee, offer.ticket_type_id, quantity, offer.price_minor)
    order = uuid4()
    deadline = inventory.allocate(order, offer, quantity)
    commit(store, order, 0, created, SeatsHeld(offer.event_id, deadline.isoformat()))
    return dict(order_id=order, expires_at=deadline, quantity=quantity,
                total_minor=quantity * offer.price_minor, currency=created.currency)


def expire(store: EventStore, inventory: Inventory):
    orders = inventory.release_due()
    for key in orders:
        stream = replay(key, store.load(key))
        commit(store, key, stream.version, HoldExpired())
    return len(orders)
