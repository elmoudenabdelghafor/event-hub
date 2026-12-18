from typing import Protocol
from ..domain.attempt import Attempt


class Provider(Protocol):
    def charge(self, attempt: Attempt) -> str: ...


class Ledger(Protocol):
    def settle(self, attempt: Attempt, provider: Provider, reverse: bool) -> str: ...


def process(ledger: Ledger, provider: Provider, attempt: Attempt, reverse=False):
    return ledger.settle(attempt, provider, reverse)
