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

    def test_uncertain_reversal_is_rescheduled_but_charge_compensates(self):
        from services.booking.application.checkout import AmbiguousPayment
        port = Mock()
        port.request.side_effect = AmbiguousPayment()
        fallback = PendingFallback(port)
        with self.assertRaises(Deferred):
            fallback.request("id", "reverse")
        with self.assertRaises(AmbiguousPayment):
            fallback.request("id", "charge")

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


class ServiceContracts(TestCase):
    def test_authenticated_internal_boundaries(self):
        from uuid import uuid4
        from fastapi.testclient import TestClient
        from gateway.main import app as gateway
        from services.booking.bootstrap.main import app as booking
        from services.catalog.bootstrap.main import app as catalog
        from services.notification.bootstrap.main import app as notification
        from services.reporting.bootstrap.main import app as reporting
        from services.payment.bootstrap.main import app as payment
        scope = str(uuid4())
        wrong = {"X-Tenant-Id": scope, "X-Attendee-Id": scope, "Idempotency-Key": scope,
                 "X-Catalog-Key": "invalid", "X-Booking-Key": "invalid",
                 "X-Ops-Key": "invalid", "X-Payment-Key": "invalid"}
        key = str(uuid4())
        with patch.dict(os.environ, OPS_INTERNAL_KEY=key, CATALOG_INTERNAL_KEY=key,
                        BOOKING_INTERNAL_KEY=key, PAYMENT_INTERNAL_KEY=key):
            for app, path in [(gateway, f"/api/internal/delivery/{scope}"),
                              (catalog, "/tenant/events"), (booking, "/orders"),
                              (notification, "/messages"), (reporting, "/sales")]:
                with self.subTest(path=path):
                    client = TestClient(app)
                    self.addCleanup(client.close)
                    self.assertEqual(client.get(path, headers=wrong).status_code, 403)
                    self.assertEqual(client.get(path).status_code, 422)
            client = TestClient(payment)
            self.addCleanup(client.close)
            url = f"/payments/{scope}/reverse"
            data = {"amount_minor": 100, "refund_minor": 101}
            self.assertEqual(client.post(url, headers=wrong, json=data).status_code, 403)
            correct = wrong | {"X-Payment-Key": key}
            self.assertEqual(client.post(url, headers=correct, json=data).status_code, 422)

    def test_public_and_provider_body_contracts(self):
        from gateway.main import app
        from services.catalog.bootstrap.main import app as catalog
        from services.booking.bootstrap.main import app as booking
        public = app.openapi()["components"]["schemas"]
        for service, models in [(catalog, ("Details", "Event", "Ticket")),
                                (booking, ("HoldRequest", "HoldReceipt", "PayRequest", "Scan"))]:
            schemas = service.openapi()["components"]["schemas"]
            for model in models:
                self.assertEqual(public[model], schemas[model])

    def test_request_models_forbid_unrecognized_fields(self):
        from fastapi.routing import APIRoute
        from gateway.main import app
        from services.catalog.bootstrap.main import app as catalog
        from services.booking.bootstrap.main import app as booking
        from services.payment.bootstrap.main import app as payment
        for service in (app, catalog, booking, payment):
            for route in service.routes:
                if isinstance(route, APIRoute) and route.body_field:
                    model = route.body_field.type_
                    self.assertEqual(model.model_config.get("extra"), "forbid", route.path)
