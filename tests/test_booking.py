import unittest
from uuid import uuid4

from services.booking.adapters.codec import decode, encode
from services.booking.application.streams import Record, replay
from services.booking.domain.aggregates import (
    OrderCancelled, OrderCreated, TicketCheckedIn, TicketIssued,
)


class AggregateTests(unittest.TestCase):
    def test_legacy_price_upcast_preserves_source(self):
        attendee, kind = uuid4(), uuid4()
        original = {"attendee_id": str(attendee), "ticket_type_id": str(kind),
                    "quantity": 3, "unit_price_mad": 125}
        event = decode("OrderCreated", 1, original)
        self.assertEqual(original["unit_price_mad"], 125)
        self.assertEqual(encode(event)[1], 2)
        self.assertEqual(decode(*encode(event)), event)
        self.assertEqual(replay(uuid4(), [Record(1, event)]).state.total_minor, 37500)
        with self.assertRaises(ValueError):
            decode("OrderCreated", 3, original)

    def test_replay_cancelled_order(self):
        key = uuid4()
        history = [Record(1, OrderCreated(uuid4(), uuid4(), 2, 99)),
                   Record(2, OrderCancelled("expired"))]
        order = replay(key, history)
        self.assertEqual(order, replay(key, history))
        self.assertEqual(order.state.cancellation.reason, "expired")
        with self.assertRaises(ValueError):
            order.apply(OrderCancelled("again"))

    def test_ticket_check_in_once(self):
        event = TicketCheckedIn(uuid4())
        ticket = replay(uuid4(), [Record(1, TicketIssued(uuid4(), uuid4())), Record(2, event)])
        self.assertEqual(ticket.state.check_in, event)
        with self.assertRaises(ValueError):
            ticket.apply(TicketCheckedIn(uuid4()))

    def test_invalid_histories(self):
        order = OrderCreated(uuid4(), uuid4(), 1, 0)
        for events in ([Record(2, order)], [Record(1, order), Record(1, order)],
                       [Record(1, OrderCancelled("early"))],
                       [Record(1, order), Record(2, TicketCheckedIn(uuid4()))]):
            with self.assertRaises(ValueError):
                replay(uuid4(), events)

    def test_invalid_order_values(self):
        for qty, amount in [(0, 1), (1, -1), (1.5, 5), (True, 9)]:
            with self.assertRaises(ValueError):
                OrderCreated(uuid4(), uuid4(), qty, amount)
