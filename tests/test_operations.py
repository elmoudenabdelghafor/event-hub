import os
from unittest import TestCase, IsolatedAsyncioTestCase
from unittest.mock import Mock, AsyncMock, patch

from fastapi import HTTPException
from gateway.limits import limit
from services.booking.application.resilience import (
    PendingFallback, CircuitBreaker, Deferred, Unreachable, backoff,
)


class ResilienceTests(TestCase):
    def test_circuit_suppresses_calls_then_probes(self):
        calls = Mock()
        calls.request.side_effect = [Unreachable(), Unreachable(), Unreachable(), "paid"]
        now = [0]
        states = []
        port = PendingFallback(CircuitBreaker(calls, states.append, lambda: now[0]))
        for _ in range(5):
            with self.assertRaises(Deferred):
                port.request("id", "charge")
        self.assertEqual(calls.request.call_count, 3)
        now[0] = 8
        self.assertEqual(port.request("id", "charge"), "paid")
        self.assertEqual(states, ["open", "half_open", "closed"])

    def test_backoff_bound(self):
        for i in range(50):
            delay = backoff(i)
            self.assertGreaterEqual(delay, min(15, 2**i)/2)
            self.assertLessEqual(delay, min(15, 2**i))


class QuotaTests(IsolatedAsyncioTestCase):
    async def test_boundary_and_separate_keys(self):
        store = AsyncMock()
        store.eval.side_effect = [300, 301, 1]
        with patch.dict(os.environ, REDIS_URL="redis://redis"), patch("gateway.limits.client", return_value=store):
            await limit("a", "holds", 300)
            with self.assertRaises(HTTPException) as failure:
                await limit("a", "holds", 300)
            self.assertEqual(failure.exception.status_code, 429)
            await limit("b", "holds", 300)
        self.assertNotEqual(store.eval.call_args_list[0].args[2], store.eval.call_args_list[-1].args[2])
