from concurrent.futures import ThreadPoolExecutor
import secrets
import asyncio
import os
import httpx
from threading import Barrier
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb
from testcontainers.core.container import DockerContainer
from testcontainers.core.waiting_utils import wait_for_logs

from libs.platform_common.tenant import tenant_scope
from services.booking.adapters.postgres import transaction
from services.booking.application.streams import VersionConflict, commit, replay
from services.booking.bootstrap.migrate import migrate
from services.booking.domain.aggregates import OrderCancelled, OrderCreated, TicketIssued
from contracts.catalog import Event
from services.booking.bootstrap.main import app as booking
from services.booking.bootstrap.expiry import sweep
from services.booking.application.holds import Offer, reserve
from services.booking.adapters.inventory import PostgresInventory
from services.booking.adapters.dashboard import history, sales
from services.booking.adapters.checkout import begin, advance, finish, InvalidCheckout
from services.booking.domain.saga import label
from unittest.mock import Mock


class BookingStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        password = secrets.token_hex(24)
        cls.owner_password = password
        pg = (DockerContainer("postgres:16-alpine").with_env("POSTGRES_PASSWORD", password)
              .with_exposed_ports(5432))
        cls.enterClassContext(pg)
        wait_for_logs(pg, "PostgreSQL init process complete", timeout=90)
        params = dict(host=pg.get_container_host_ip(), port=pg.get_exposed_port(5432),
                      dbname="postgres", autocommit=True)
        deadline = time.monotonic() + 30
        while True:
            try:
                cls.owner = cls.enterClassContext(psycopg.connect(
                    **params, user="postgres", password=password, connect_timeout=3))
                break
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.25)
        cls.app = dict(params, user="booking_app", password=secrets.token_hex(24))
        migrate(cls.owner, cls.app["password"])
        migrate(cls.owner, cls.app["password"])

    def setUp(self):
        self.tenant, self.key = uuid4(), uuid4()
        self.event = OrderCreated(uuid4(), uuid4(), 2, 300)
        self.db = self.enterContext(psycopg.connect(**self.app))
        self.enterContext(tenant_scope(self.tenant))


    def test_bulk_cancellation_retry(self):
        from services.booking.adapters.cancellation import cancel_event
        from services.booking.application.holds import Unavailable
        from services.booking.domain.saga import PaymentSucceeded, TicketsIssued
        offer = Offer(uuid4(), uuid4(), 20, 501)
        payments = Mock()
        payments.request.return_value = "refunded"
        with transaction(self.db) as store:
            inventory = PostgresInventory(self.db)
            keys = []
            for _ in range(10):
                key = reserve(store, inventory, uuid4(), offer, 2)["order_id"]
                stream = begin(store, key, "success")
                commit(store, key, stream.version, PaymentSucceeded(2), TicketsIssued())
                keys.append(key)
            cancel_event(store, offer.event_id)
            cancel_event(store, offer.event_id)
            with self.assertRaises(Unavailable):
                inventory.allocate(uuid4(), offer, 1)
            for key in keys:
                message = {"event_type": "CompensationRequested", "payload": {"stream_id": str(key)}}
                for _ in range(2):
                    advance(store, message, payments, Mock())
                self.assertEqual(replay(key, store.load(key)).state.phase.refund_minor, 1002)
            self.assertEqual(payments.request.call_count, 10)
            self.assertEqual(self.db.execute("SELECT available FROM inventory "
                                            "WHERE ticket_type_id=%s", (offer.ticket_type_id,)).fetchone(), (20,))

    def test_consumer_dedup_retries_and_replay(self):
        from services.notification.bootstrap.migrate import schema
        from services.notification.adapters.delivery import consume, dispatch
        from services.reporting.adapters import projections
        from libs.platform_common.consumer import scoped
        with patch.dict(os.environ, APP_PASSWORD=self.app["password"]), self.owner.transaction():
            schema(self.owner)
            projections.schema(self.owner)
        db = self.enterContext(psycopg.connect(**(self.app | {"user": "consumer_app"})))
        fact = dict(order_id=str(self.key), buyer=str(uuid4()), info={"title": "Demo",
                    "starts_at": "2099-01-01T12:00:00Z"}, ticket_type=str(uuid4()), capacity=8,
                    quantity=2, amount=501, position=5, event_id=str(uuid4()), data={})
        msg = dict(tenant_id=str(self.tenant), event_id=str(uuid4()), event_type="TicketsIssued",
                   occurred_at="2025-01-01T00:00:00Z", payload=fact)
        broker = Mock()
        with scoped(db, self.tenant):
            for _ in range(2):
                consume(db, msg)
                projections.consume(db, msg)
            self.assertEqual(db.execute("SELECT count(*) FROM deliveries").fetchone(), (4,))
            self.assertEqual(db.execute("SELECT count(*) FROM journal").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT sold,remaining,revenue FROM sales").fetchone(), (2, 6, 501))
            db.execute("UPDATE deliveries SET state='suppressed' WHERE channel='sms'")
            with patch("services.notification.adapters.delivery.deliver", side_effect=httpx.ConnectError("down")):
                for _ in range(4):
                    db.execute("UPDATE deliveries SET due=now() WHERE kind='confirmation'")
                    dispatch(db, broker, self.tenant)
            broker.basic_publish.assert_called_once()
            self.assertEqual(broker.basic_publish.call_args.args[1], "notification.dead")
            self.assertEqual(db.execute("SELECT attempts FROM deliveries WHERE state='dead'").fetchone(), (4,))
            cancelled = msg | dict(event_id=str(uuid4()), event_type="SeatsReleased",
                                   payload=fact | dict(issued=True, position=7,
                                   data=dict(cancelled=True, refund_minor=251)))
            consume(db, cancelled)
            consume(db, msg)
            projections.consume(db, cancelled)
            self.assertEqual(db.execute("SELECT count(*) FROM deliveries WHERE kind='reminder' "
                                        "AND state='pending'").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT sold,remaining,revenue FROM sales").fetchone(), (0, 8, 250))
        with scoped(db, uuid4()):
            self.assertFalse(db.execute("SELECT * FROM sales").fetchone())
            self.assertFalse(db.execute("SELECT * FROM deliveries").fetchone())
        with self.owner.transaction():
            projections.replay(self.owner)

    def counts(self):
        return tuple(self.owner.execute(f"SELECT count(*) FROM {table} WHERE tenant_id=%s",
                                        (self.tenant,)).fetchone()[0]
                     for table in ("booking_events", "outbox"))

    def test_replay_after_commit_and_isolation(self):
        with transaction(self.db) as store:
            original = commit(store, self.key, 0, self.event, OrderCancelled("expired"))
        self.assertEqual(self.counts(), (2, 2))
        with transaction(self.db) as store:
            self.assertEqual(replay(self.key, store.load(self.key)), original)
            with self.assertRaises(VersionConflict):
                store.append(self.key, 1, [self.event])
        with tenant_scope(uuid4()), transaction(self.db) as store:
            self.assertEqual(store.load(self.key), [])
            commit(store, self.key, 0, TicketIssued(uuid4(), uuid4()))
        self.assertEqual(self.db.execute("SELECT * FROM booking_events").fetchall(), [])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            self.db.execute("DELETE FROM booking_events")
        rows = self.owner.execute("""
            SELECT position, envelope FROM booking_events JOIN outbox USING(event_id)
            WHERE booking_events.tenant_id=%s ORDER BY position
        """, (self.tenant,)).fetchall()
        self.assertEqual([pos for pos, _ in rows], [1, 2])
        for pos, envelope in rows:
            self.assertEqual(envelope["payload"]["position"], pos)
            self.assertEqual(envelope["payload"]["stream_id"], str(self.key))

    def test_concurrent_writers(self):
        ready = Barrier(2, timeout=10)

        def write(_):
            with psycopg.connect(**self.app) as db, tenant_scope(self.tenant), transaction(db) as store:
                self.assertEqual(store.load(self.key), [])
                ready.wait()
                try:
                    store.append(self.key, 0, [self.event])
                    return "ok"
                except VersionConflict:
                    return "conflict"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(write, range(2)), ["ok", "conflict"])
        self.assertEqual(self.counts(), (1, 1))

    def test_rollback_batch(self):
        from libs.platform_common.outbox import enqueue

        def fail_second(db, message):
            if message.payload["position"] == 2:
                raise RuntimeError("outbox failure")
            enqueue(db, message)

        with transaction(self.db) as store:
            with patch("services.booking.adapters.postgres.enqueue", fail_second):
                with self.assertRaisesRegex(RuntimeError, "outbox failure"):
                    commit(store, self.key, 0, self.event, OrderCancelled("expired"))
            self.assertEqual(store.load(self.key), [])
        self.assertEqual(self.counts(), (0, 0))

    def test_historical_stream(self):
        data = {"attendee_id": str(uuid4()), "ticket_type_id": str(uuid4()),
                "unit_price_mad": 85, "quantity": 2}
        self.owner.execute("""
            INSERT INTO booking_events VALUES (%s,%s,1,%s,'OrderCreated',1,%s,now())
        """, (self.tenant, self.key, uuid4(), Jsonb(data)))
        with transaction(self.db) as store:
            stream = commit(store, self.key, 1, OrderCancelled("expired"))
            self.assertEqual(stream.state.total_minor, 17000)
            self.assertEqual(replay(self.key, store.load(self.key)), stream)
        row = self.owner.execute("SELECT schema_version,payload FROM booking_events "
                                 "WHERE stream_id=%s AND position=1", (self.key,)).fetchone()
        self.assertEqual(row, (1, data))

    def test_flash_sale_and_scheduled_expiry(self):
        event_id, kind = uuid4(), uuid4()
        event = Event(id=event_id, tenant_id=self.tenant, title="Concert", city="Rabat",
                      category="Music", state="published", starts_at="2099-01-01T20:00:00Z",
                      tickets=[dict(id=kind, name="General", price_minor=1500, capacity=10)])
        secret = secrets.token_hex(32)
        env = {"PGHOST": self.app["host"], "PGPORT": str(self.app["port"]),
               "PGDATABASE": self.app["dbname"], "PGUSER": self.app["user"],
               "PGPASSWORD": self.app["password"], "BOOKING_INTERNAL_KEY": secret}

        async def race():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=booking),
                                         base_url="http://booking") as api:
                return await asyncio.gather(*(api.post("/holds", json={
                    "event_id": str(event_id), "ticket_type_id": str(kind), "quantity": 1},
                    headers={"X-Attendee-Id": str(uuid4()), "X-Booking-Key": secret})
                    for _ in range(100)))

        with patch.dict(os.environ, env), patch("services.booking.bootstrap.main.published",
                                               return_value=event):
            responses = asyncio.run(race())
        statuses = [r.status_code for r in responses]
        self.assertEqual(statuses.count(201), 10)
        self.assertEqual(statuses.count(409), 90)
        self.assertEqual(self.counts(), (20, 20))
        self.assertEqual(self.owner.execute(
            "SELECT available FROM inventory WHERE tenant_id=%s", (self.tenant,)).fetchone(), (0,))
        self.assertEqual(self.owner.execute("""
            SELECT count(*) FROM seat_holds WHERE tenant_id=%s
            AND expires_at BETWEEN now()+interval '9 minutes' AND now()+interval '10 minutes'
        """, (self.tenant,)).fetchone(), (10,))
        self.assertEqual(sweep(self.db), 0)
        self.owner.execute("UPDATE seat_holds SET expires_at=now()-interval '1 second' "
                           "WHERE tenant_id=%s", (self.tenant,))

        def worker(_):
            with psycopg.connect(**self.app) as db:
                return sweep(db)

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(worker, range(2))), 10)
        self.assertEqual(sweep(self.db), 0)
        self.assertEqual(self.counts(), (30, 30))
        with transaction(self.db) as store:
            self.assertEqual(self.db.execute("SELECT available FROM inventory").fetchone(), (10,))
            for (key,) in self.db.execute("SELECT order_id FROM seat_holds").fetchall():
                self.assertTrue(replay(key, store.load(key)).state.expired)
        print("Flash sale: 100 requests, 10 held, 90 rejected, 10 released once")

    def test_hold_rollback(self):
        offer = Offer(uuid4(), uuid4(), 10, 200)
        with self.assertRaises(RuntimeError), transaction(self.db) as store:
            reserve(store, PostgresInventory(self.db), uuid4(), offer, 3)
            raise RuntimeError("simulated failure")
        self.assertEqual(self.counts(), (0, 0))
        with transaction(self.db):
            self.assertEqual(self.db.execute("SELECT count(*) FROM inventory").fetchone(), (0,))

    def test_dashboard_isolation(self):
        offer = Offer(uuid4(), uuid4(), 2, 450)
        buyer = uuid4()
        with transaction(self.db) as store:
            key = reserve(store, PostgresInventory(self.db), buyer, offer, 2)["order_id"]
        with patch.dict(os.environ, PGHOST=self.app["host"], PGPORT=str(self.app["port"]),
                        PGDATABASE=self.app["dbname"], PGUSER=self.app["user"],
                        PGPASSWORD=self.app["password"]):
            self.assertEqual(history(uuid4()), [])
            row, = history(buyer)
            self.assertEqual((row["order_id"], row["status"], row["total_minor"]),
                             (key, "SeatsHeld", 900))
            self.assertEqual(sales(self.tenant), [])
            with transaction(self.db) as store:
                begin(store, key, "success")
                payments = Mock()
                payments.request.return_value = "paid"
                pending = self.db.execute("SELECT envelope FROM outbox "
                                          "WHERE envelope->>'event_type'='PaymentPending'").fetchone()[0]
                advance(store, pending, payments, Mock())
                cause = self.db.execute("SELECT event_id FROM outbox "
                                        "WHERE envelope->>'event_type'='PaymentSucceeded'").fetchone()[0]
                finish(store, {"event_type": "TicketsGenerated", "payload": {
                    "stream_id": str(key), "cause": str(cause)}})
            self.assertEqual(history(buyer)[0]["status"], "TicketsIssued")
            self.assertEqual(sales(uuid4()), [])
            self.assertEqual(sales(self.tenant), [{"event_id": offer.event_id, "sold": 2,
                                                  "revenue": 900, "scanned": 0}])

    def test_generation_failure_refunds_once(self):
        offer = Offer(uuid4(), uuid4(), 2, 450)
        payments = Mock()
        payments.request.side_effect = ["paid", "refunded"]
        with transaction(self.db) as store:
            inventory = PostgresInventory(self.db)
            key = reserve(store, inventory, uuid4(), offer, 2)["order_id"]
            begin(store, key, "success")
            begin(store, key, "success")
            with self.assertRaises(InvalidCheckout):
                begin(store, key, "decline")

            def message(kind):
                return self.db.execute("SELECT envelope FROM outbox WHERE envelope->>'event_type'=%s",
                                       (kind,)).fetchone()[0]

            pending = message("PaymentPending")
            advance(store, pending, payments, Mock())
            advance(store, pending, payments, Mock())
            paid = message("PaymentSucceeded")
            result = {"event_type": "GenerationFailed", "payload": {
                "stream_id": str(key), "cause": paid["event_id"]}}
            finish(store, result)
            reverse = message("CompensationRequested")
            advance(store, reverse, payments, Mock())
            advance(store, reverse, payments, Mock())
            finish(store, result | {"event_type": "TicketsGenerated"})
            self.assertEqual(payments.request.call_count, 2)
            self.assertEqual(label(replay(key, store.load(key)).state), "Refunded")
            self.assertEqual(self.db.execute("SELECT available FROM inventory").fetchone(), (2,))
            self.assertFalse(self.db.execute(
                "SELECT 1 FROM booking_events WHERE kind='TicketIssued'").fetchone())

    def test_expired_hold_cannot_start_payment(self):
        with transaction(self.db) as store:
            key = reserve(store, PostgresInventory(self.db), uuid4(),
                          Offer(uuid4(), uuid4(), 1, 100), 1)["order_id"]
        self.owner.execute("UPDATE seat_holds SET expires_at=now()-interval '1 second' "
                           "WHERE order_id=%s", (key,))
        with transaction(self.db) as store, self.assertRaises(InvalidCheckout):
            begin(store, key, "success")
        self.assertEqual(sweep(self.db), 1)
        with transaction(self.db) as store:
            self.assertEqual(label(replay(key, store.load(key)).state), "Expired")

    def test_payment_idempotency_and_reversal_fence(self):
        from services.payment.bootstrap.migrate import migrate as migrate_payment
        from services.payment.adapters.ledger import PostgresLedger, Conflict
        from services.payment.domain.attempt import Attempt
        password = secrets.token_hex(24)
        self.owner.execute("CREATE DATABASE payment_test")
        params = self.app | {"dbname": "payment_test", "user": "postgres",
                             "password": self.owner_password}
        with psycopg.connect(**params) as db:
            migrate_payment(db, password)
        ledger, provider = PostgresLedger(), Mock()
        provider.charge.return_value = "paid"
        charge = Attempt(self.key, 100, "success")
        with patch.dict(os.environ, PGHOST=self.app["host"], PGPORT=str(self.app["port"]),
                        PGDATABASE="payment_test", PGUSER="payment_app", PGPASSWORD=password):
            for _ in range(2):
                self.assertEqual(ledger.settle(charge, provider, False), "paid")
            with self.assertRaises(Conflict):
                ledger.settle(Attempt(self.key, 200, "success"), provider, False)
            for reverse in (True, True, False):
                self.assertEqual(ledger.settle(charge, provider, reverse), "refunded")
            late = Attempt(uuid4(), 100, "success")
            self.assertEqual(ledger.settle(late, provider, True), "void")
            self.assertEqual(ledger.settle(late, provider, False), "void")
            provider.charge.assert_called_once()
