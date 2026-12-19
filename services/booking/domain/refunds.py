"""Policy amounts use integer centimes. Odd half-centimes round up."""
from typing import Protocol


class RefundPolicy(Protocol):
    def __call__(self, total: int) -> int: ...


def full(total: int) -> int:
    return total


def partial(total: int) -> int:
    return (total + 1) // 2


def none(total: int) -> int:
    return 0


POLICIES: dict[str, RefundPolicy] = {"full": full, "partial": partial, "none": none}
