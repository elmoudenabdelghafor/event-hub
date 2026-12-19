import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from uuid import uuid4

from services.catalog.application.catalog import Catalog, Missing, Repository
from services.catalog.domain.event import Conflict


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.repo = Mock(spec=Repository)
        self.catalog = Catalog(self.repo)
        self.event = self.catalog.create(uuid4(), {"title": "Jazz"})
        self.repo.load.return_value = self.event
        self.key = self.event["id"]
        self.ticket = {"name": "General", "price_minor": 4500, "capacity": 10}

    def test_edit_and_delete(self):
        self.catalog.change(self.key, "edit", {"title": "Updated"})
        self.assertEqual(self.event["title"], "Updated")
        self.catalog.change(self.key, "delete")
        self.repo.delete.assert_called_once_with(self.key)
        self.repo.load.return_value = None
        with self.assertRaises(Missing):
            self.catalog.get(self.key)

    def test_ticket_validation(self):
        for change in ({"capacity": 0}, {"price_minor": -1}):
            with self.assertRaises(Conflict):
                self.catalog.change(self.key, "ticket", self.ticket | change)
        self.catalog.change(self.key, "ticket", self.ticket)
        with self.assertRaises(Conflict):
            self.catalog.change(self.key, "ticket", self.ticket)

    def test_lifecycle_and_messages(self):
        with self.assertRaises(Conflict):
            self.catalog.change(self.key, "approve")
        self.catalog.change(self.key, "ticket", self.ticket)
        for action, state in (("approve", "published"), ("suspend", "suspended"),
                              ("approve", "published"), ("cancel", "cancelled")):
            self.assertEqual(self.catalog.change(self.key, action)["state"], state)
        self.assertEqual([call.args[0] for call in self.repo.emit.call_args_list],
                         ["TicketTypeDefined", "EventPublished", "EventSuspended",
                          "EventPublished", "EventCancelled"])
        for action in ("approve", "edit", "ticket", "delete", "cancel"):
            with self.assertRaises(Conflict):
                self.catalog.change(self.key, action)

    def test_remove_is_terminal(self):
        self.catalog.change(self.key, "remove")
        self.assertEqual(self.event["state"], "cancelled")
        self.assertEqual(self.repo.emit.call_args.args[1]["reason"], "remove")


class ContractTests(unittest.TestCase):
    def test_openapi(self):
        from gateway.main import app
        from services.catalog.bootstrap.main import app as catalog
        from services.booking.bootstrap.main import app as booking
        from services.payment.bootstrap.main import app as payment
        from services.notification.bootstrap.main import app as notification
        from services.reporting.bootstrap.main import app as reporting
        for name, api in (("gateway", app), ("catalog", catalog), ("booking", booking),
                          ("payment", payment),
                          ("notification", notification), ("reporting", reporting)):
            spec = Path(f"contracts/{name}.openapi.json")
            self.assertEqual(json.loads(spec.read_text(encoding="utf-8")), api.openapi())
