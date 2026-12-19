from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Attempt:
    order: UUID
    amount: int
    mode: str
    refund_minor: int | None = None

    def __post_init__(self):
        if self.refund_minor is not None and not 0 <= self.refund_minor <= self.amount:
            raise ValueError("Invalid refund amount")
        if self.amount < 0 or self.mode not in ("success", "decline", "timeout", "5xx"):
            raise ValueError("Invalid simulated payment")
