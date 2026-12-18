"""Pure Booking state transitions. Replay never calls external services."""
from dataclasses import dataclass, replace
from uuid import UUID


@dataclass(frozen=True)
class OrderCreated:
    attendee_id: UUID
    ticket_type_id: UUID
    quantity: int
    unit_price_minor: int
    currency: str = "MAD"

    def __post_init__(self):
        if type(self.quantity) is not int or self.quantity < 1:
            raise ValueError("Quantity must be a positive integer")
        if type(self.unit_price_minor) is not int or self.unit_price_minor < 0:
            raise ValueError("Price must be non-negative minor units")
        if self.currency != "MAD":
            raise ValueError("Only MAD is supported")


@dataclass(frozen=True)
class OrderCancelled:
    reason: str

    def __post_init__(self):
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("Cancellation requires a reason")


@dataclass(frozen=True)
class TicketIssued:
    order_id: UUID
    ticket_type_id: UUID


@dataclass(frozen=True)
class TicketCheckedIn:
    check_in_id: UUID


@dataclass(frozen=True)
class SeatsHeld:
    event_id: UUID
    expires_at: str


@dataclass(frozen=True)
class HoldExpired:
    pass


Event = OrderCreated | OrderCancelled | TicketIssued | TicketCheckedIn | SeatsHeld | HoldExpired


@dataclass(frozen=True)
class Order:
    id: UUID
    details: OrderCreated
    cancellation: OrderCancelled | None = None
    hold: SeatsHeld | None = None
    expired: bool = False

    @property
    def total_minor(self):
        return self.details.quantity * self.details.unit_price_minor


@dataclass(frozen=True)
class Ticket:
    id: UUID
    issuance: TicketIssued
    check_in: TicketCheckedIn | None = None


def evolve(key: UUID, state: Order | Ticket | None, event: Event) -> Order | Ticket:
    if state is None:
        if isinstance(event, OrderCreated):
            return Order(key, event)
        if isinstance(event, TicketIssued):
            return Ticket(key, event)
    if isinstance(state, Order) and not state.cancellation and not state.expired:
        if isinstance(event, SeatsHeld) and state.hold is None:
            return replace(state, hold=event)
        if isinstance(event, HoldExpired) and state.hold is not None:
            return replace(state, expired=True, hold=None)
        if isinstance(event, OrderCancelled) and state.hold is None:
            return replace(state, cancellation=event)
    if isinstance(state, Ticket) and isinstance(event, TicketCheckedIn) and not state.check_in:
        return replace(state, check_in=event)
    raise ValueError(f"Invalid transition for {type(event).__name__}")
