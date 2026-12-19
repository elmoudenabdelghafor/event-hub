import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from functions.ticket_generator.handler import handler
from libs.platform_common.tickets import artifact, sign, verify, ticket_keys
from services.booking.application.streams import Stream
from services.booking.domain.aggregates import OrderCreated, SeatsHeld, HoldExpired
from services.booking.domain.saga import (
    PaymentPending, PaymentSucceeded, CompensationRequested, SeatsReleased, TicketsIssued, label,
)


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.order = Stream(uuid4()).apply(OrderCreated(uuid4(), uuid4(), 2, 500))
        self.held = self.order.apply(SeatsHeld(uuid4(), "2030-01-01T00:00:00Z"))
        self.pending = self.held.apply(PaymentPending("success"))
        self.paid = self.pending.apply(PaymentSucceeded(2))
        self.tenant = uuid4()
        self.enterContext(patch.dict(os.environ, TICKET_SIGNING_KEY=os.urandom(32).hex(),
                                     TICKET_BUCKET=""))

    def test_state_sequence(self):
        issued = self.paid.apply(TicketsIssued())
        self.assertEqual([label(s.state) for s in (
            self.order, self.held, self.pending, self.paid, issued)],
            ["Created", "SeatsHeld", "PaymentPending", "Paid", "TicketsIssued"])
        with self.assertRaises(ValueError):
            issued.apply(TicketsIssued())

    def test_no_issuance_after_failure_or_before_payment(self):
        reversing = self.paid.apply(CompensationRequested("delivery failed"))
        for stream in (self.order, self.held, self.held.apply(HoldExpired()), self.pending,
                       reversing, reversing.apply(SeatsReleased(True))):
            with self.assertRaises(ValueError):
                stream.apply(TicketsIssued())
        with self.assertRaises(ValueError):
            self.pending.apply(PaymentSucceeded(3))

    def test_signature_and_tenant_binding(self):
        ticket = uuid4()
        code = sign(self.tenant, ticket)
        self.assertEqual(verify(self.tenant, code), ticket)
        for scope, text in ((uuid4(), code), (self.tenant, code + "0"),
                            (self.tenant, "bad"), (self.tenant, "☃")):
            with self.assertRaises(ValueError):
                verify(scope, text)

    def test_duplicate_trigger_writes_same_two_pdfs(self):
        message = {"event_type": "PaymentSucceeded", "version": 1,
                   "tenant_id": str(self.tenant),
                   "payload": {"stream_id": str(self.order.key), "data": {"quantity": 2}}}
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, TICKET_DIR=root):
            handler(message)
            handler(message)
            self.assertEqual(len(list(Path(root).rglob("*.pdf"))), 2)
            for key in ticket_keys(self.order.key, 2):
                self.assertTrue(artifact(self.tenant, key).startswith(b"%PDF"))
        save = Mock()
        with self.assertRaises(ValueError):
            handler(message | {"event_type": "PaymentPending"}, save)
        save.assert_not_called()

    def test_private_bucket_adapter(self):
        with patch.dict(os.environ, TICKET_BUCKET="private"), patch("boto3.client") as client:
            ticket = uuid4()
            artifact(self.tenant, ticket, b"pdf")
            client.return_value.put_object.assert_called_once_with(
                Bucket="private", Key=f"{self.tenant}/{ticket}.pdf",
                Body=b"pdf", ContentType="application/pdf")

    def test_refund_strategy_selection(self):
        from services.booking.domain.refunds import POLICIES
        self.assertEqual([POLICIES[key](501) for key in ("full", "partial", "none")], [501, 251, 0])

    def test_email_delivery_key_and_sms_simulation(self):
        from services.notification.adapters.delivery import deliver
        with patch.dict(os.environ, RESEND_API_KEY="local-test", EMAIL_FROM="test@example.com",
                        OPS_INTERNAL_KEY="test"), patch("httpx.get") as get, patch("httpx.post") as post:
            get.return_value.raise_for_status.return_value.json.return_value = {
                "channels": ["email", "sms"], "email": "buyer@example.org"}
            args = self.tenant, uuid4(), uuid4()
            for _ in range(2):
                self.assertEqual(deliver(*args, "email", "reminder", "Show"), "sent")
            self.assertEqual(deliver(*args, "sms", "reminder", "Show"), "simulated")
            self.assertEqual(post.call_count, 2)
            for call in post.call_args_list:
                self.assertEqual(call.kwargs["headers"]["Idempotency-Key"], str(args[1]))
                self.assertEqual(call.kwargs["json"]["to"], ["buyer@example.org"])
