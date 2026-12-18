"""Order state transitions. Invalid events cannot advance the saga."""
from dataclasses import dataclass


@dataclass(frozen=True)
class PaymentPending:
    mode: str


@dataclass(frozen=True)
class PaymentSucceeded:
    quantity: int


@dataclass(frozen=True)
class CompensationRequested:
    reason: str


@dataclass(frozen=True)
class SeatsReleased:
    refunded: bool


@dataclass(frozen=True)
class TicketsIssued:
    pass


SagaEvent = PaymentPending | PaymentSucceeded | CompensationRequested | SeatsReleased | TicketsIssued


class State:
    def advance(self, event):
        raise ValueError(f"Cannot apply {type(event).__name__} to {type(self).__name__}")


@dataclass(frozen=True)
class Created(State):
    pass


@dataclass(frozen=True)
class Held(State):
    def advance(self, event):
        if isinstance(event, PaymentPending):
            return Pending(event.mode)
        return super().advance(event)


@dataclass(frozen=True)
class Pending(State):
    mode: str

    def advance(self, event):
        if isinstance(event, PaymentSucceeded):
            return Paid(self.mode)
        if isinstance(event, CompensationRequested):
            return Reversing(self.mode, event.reason)
        return super().advance(event)


@dataclass(frozen=True)
class Paid(State):
    mode: str

    def advance(self, event):
        if isinstance(event, TicketsIssued):
            return Issued(self.mode)
        if isinstance(event, CompensationRequested):
            return Reversing(self.mode, event.reason)
        return super().advance(event)


@dataclass(frozen=True)
class Reversing(State):
    mode: str
    reason: str

    def advance(self, event):
        if isinstance(event, SeatsReleased):
            return Failed(self.mode, self.reason, event.refunded)
        return super().advance(event)


@dataclass(frozen=True)
class Failed(State):
    mode: str
    reason: str
    refunded: bool


@dataclass(frozen=True)
class Issued(State):
    mode: str


def label(order):
    if order.expired:
        return "Expired"
    if order.cancellation:
        return "Cancelled"
    if isinstance(order.phase, Failed):
        return "Refunded" if order.phase.refunded else "Failed"
    return {Created: "Created", Held: "SeatsHeld", Pending: "PaymentPending",
            Paid: "Paid", Reversing: "Compensating", Issued: "TicketsIssued"}[type(order.phase)]
