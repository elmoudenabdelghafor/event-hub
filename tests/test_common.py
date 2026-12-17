import asyncio
import unittest
from uuid import uuid4

from libs.platform_common.events import EventEnvelope
from libs.platform_common.resilience import retry, timeout
from libs.platform_common.tenant import tenant_id, tenant_scope


class CommonTests(unittest.IsolatedAsyncioTestCase):
    async def test_concurrent_scopes(self):
        async def read(value):
            with tenant_scope(value):
                await asyncio.sleep(0)
                return tenant_id()

        values = [uuid4(), uuid4()]
        self.assertEqual(await asyncio.gather(*(read(v) for v in values)), values)
        with self.assertRaises(RuntimeError):
            tenant_id()

    def test_scope_restores_after_error(self):
        outer = uuid4()
        with tenant_scope(outer):
            with self.assertRaises(ValueError), tenant_scope(uuid4()):
                raise ValueError
            self.assertEqual(tenant_id(), outer)

    def test_envelope(self):
        with tenant_scope(uuid4()):
            event = EventEnvelope(event_type="Example", version=1, payload={"n": 2})
            self.assertEqual(event.tenant_id, tenant_id())
            self.assertEqual(EventEnvelope.model_validate_json(event.model_dump_json()), event)
            with self.assertRaises(ValueError):
                EventEnvelope(event_type="Example", version=0, payload={})

    async def test_timeout_has_bounded_retries(self):
        calls = []

        @retry(attempts=2, base_delay=0)
        @timeout(0.01)
        async def slow():
            calls.append(1)
            await asyncio.sleep(10)

        with self.assertRaises(TimeoutError):
            await slow()
        self.assertEqual(len(calls), 2)

    async def test_only_transient_failures_retry(self):
        calls = []

        @retry(attempts=3, base_delay=0)
        async def operation():
            calls.append(1)
            if len(calls) == 1:
                raise ConnectionError
            raise ValueError

        with self.assertRaises(ValueError):
            await operation()
        self.assertEqual(len(calls), 2)
