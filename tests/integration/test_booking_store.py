from concurrent.futures import ThreadPoolExecutor
import secrets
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


class BookingStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        password = secrets.token_hex(24)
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
