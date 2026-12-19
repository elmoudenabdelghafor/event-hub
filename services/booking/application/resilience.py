"""A single saga dispatcher owns one circuit for its payment provider."""
import random
import time
from .checkout import AmbiguousPayment


class Unreachable(Exception):
    pass


class Deferred(Exception):
    pass


class CircuitBreaker:
    def __init__(self, port, observe, clock=time.monotonic):
        self.port, self.observe, self.clock = port, observe, clock
        self.failures = 0
        self.until = 0

    def request(self, order, operation):
        if self.until:
            if self.clock() < self.until:
                raise Unreachable
            self.observe("half_open")
        try:
            result = self.port.request(order, operation)
        except Unreachable:
            self.failures += 1
            if self.failures >= 3:
                self.until = self.clock() + 8
                self.observe("open")
            raise
        except Exception:
            # A response with an uncertain business outcome still proves reachability.
            self.reset()
            raise
        self.reset()
        return result

    def reset(self):
        if self.failures:
            self.observe("closed")
        self.failures = self.until = 0


class PendingFallback:
    def __init__(self, port):
        self.port = port

    def request(self, order, operation):
        try:
            return self.port.request(order, operation)
        except AmbiguousPayment as exc:
            if operation == "reverse":
                raise Deferred from exc
            raise
        except Unreachable as exc:
            raise Deferred from exc


def backoff(attempt):
    ceiling = min(15, 2 ** min(4, attempt))
    return random.uniform(ceiling / 2, ceiling)
