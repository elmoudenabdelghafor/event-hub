"""Run against a disposable PostgreSQL instance with the actual registry role."""
import secrets
import time
import unittest
from uuid import uuid4

import psycopg
from testcontainers.core.container import DockerContainer
from testcontainers.core.waiting_utils import wait_for_logs

from gateway import registry
from gateway.migrate import migrate
from libs.platform_common.tenant import tenant_scope


class IsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        owner, password = secrets.token_hex(24), secrets.token_hex(24)
        pg = DockerContainer("postgres:16-alpine").with_env("POSTGRES_PASSWORD", owner)
        pg.with_exposed_ports(5432)
        cls.enterClassContext(pg)
        wait_for_logs(pg, "PostgreSQL init process complete", timeout=90)
        conn = dict(host=pg.get_container_host_ip(), port=pg.get_exposed_port(5432),
                    dbname="postgres", autocommit=True)
        deadline = time.monotonic() + 30
        while True:
            try:
                admin = psycopg.connect(**conn, user="postgres", password=owner, connect_timeout=3)
                break
            except psycopg.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.25)
        with admin as db:
            migrate(db, password)
            migrate(db, password)
        cls.db = cls.enterClassContext(psycopg.connect(
            **conn, user="eventhub_registry", password=password))
        cls.a, cls.b = uuid4(), uuid4()
        for tenant, name in ((cls.a, "A"), (cls.b, "B")):
            with tenant_scope(tenant), registry.scoped_transaction(cls.db):
                registry.register(cls.db, tenant, name, registry.Settings(branding=name))
                registry.bind(cls.db, uuid4(), tenant, "tenant_admin")

    def test_missing_context_denies_access(self):
        for table in ("tenants", "memberships"):
            self.assertEqual(self.db.execute(f"SELECT * FROM {table}").fetchall(), [])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            registry.bind(self.db, uuid4(), self.a, "organizer_staff")
        with self.assertRaises(RuntimeError), registry.scoped_transaction(self.db):
            self.fail("Missing application context should fail")

    def test_no_cross_tenant_read_update_or_delete(self):
        with tenant_scope(self.a), registry.scoped_transaction(self.db):
            self.assertEqual(self.db.execute("SELECT id FROM tenants").fetchall(), [(self.a,)])
            self.assertEqual(self.db.execute("SELECT tenant_id FROM memberships").fetchall(),
                             [(self.a,)])
            self.assertEqual(self.db.execute(
                "UPDATE tenants SET config='{}' WHERE id=%s", (self.b,)).rowcount, 0)
            self.assertEqual(self.db.execute(
                "DELETE FROM memberships WHERE tenant_id=%s", (self.b,)).rowcount, 0)
            self.assertEqual(self.db.execute(
                "DELETE FROM tenants WHERE id=%s", (self.b,)).rowcount, 0)
        with tenant_scope(self.b), registry.scoped_transaction(self.db):
            self.assertEqual(self.db.execute("SELECT config->>'branding' FROM tenants").fetchone(),
                             ("B",))

    def test_wrong_scope_insert_and_rollback(self):
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with tenant_scope(self.a), registry.scoped_transaction(self.db):
                registry.bind(self.db, uuid4(), self.b, "organizer_staff")
        self.assertEqual(self.db.execute("SELECT * FROM tenants").fetchall(), [])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with tenant_scope(self.a), registry.scoped_transaction(self.db):
                registry.register(self.db, uuid4(), "other", registry.Settings(branding="C"))

    def test_reuse_after_commit(self):
        for tenant in (self.a, self.b, self.a):
            with tenant_scope(tenant), registry.scoped_transaction(self.db):
                self.assertEqual(self.db.execute("SELECT id FROM tenants").fetchall(), [(tenant,)])
            self.assertEqual(self.db.execute("SELECT * FROM tenants").fetchall(), [])
