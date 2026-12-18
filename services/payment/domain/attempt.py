from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Attempt:
    order: UUID
    amount: int
    mode: str

    def __post_init__(self):
        if self.amount < 0 or self.mode not in ("success", "decline", "timeout", "5xx"):
            raise ValueError("Invalid simulated payment")
