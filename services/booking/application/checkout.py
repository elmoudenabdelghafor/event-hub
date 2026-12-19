"""Orchestration decisions. External payments are keyed by order ID."""
from typing import Protocol

from ..domain.saga import PaymentSucceeded, CompensationRequested, SeatsReleased


class PaymentPort(Protocol):
    def request(self, order, operation: str) -> str: ...


class AmbiguousPayment(Exception):
    pass


def charge(order, payments: PaymentPort):
    try:
        status = payments.request(order, "charge")
    except AmbiguousPayment:
        return CompensationRequested("payment unavailable or timed out")
    if status == "paid":
        return PaymentSucceeded(order.details.quantity)
    return CompensationRequested(status)


def reverse(order, payments: PaymentPort):
    status = payments.request(order, "reverse")
    if status not in ("void", "refunded"):
        raise AmbiguousPayment
    amount = order.phase.refund_minor
    cancelled = amount is not None
    if amount is None:
        amount = order.total_minor
    if status == "void":
        amount = 0
    return SeatsReleased(status == "refunded" and amount > 0, amount, cancelled)
