import json
import os
import secrets
import unittest
from unittest.mock import patch
from uuid import uuid4

import pika
import psycopg
from fastapi.testclient import TestClient
from testcontainers.core.container import DockerContainer
from testcontainers.core.waiting_utils import wait_for_logs

from services.catalog.bootstrap.main import app
from services.catalog.bootstrap.migrate import migrate
from services.catalog.bootstrap.relay import dispatch, setup


class CatalogFlow(unittest.TestCase):
    def test_catalog_isolation_search_moderation_and_broker(self):
        password, api_key, relay_key = (secrets.token_hex(20) for _ in range(3))
        pg = (DockerContainer("postgres:16-alpine").with_env("POSTGRES_PASSWORD", password)
              .with_exposed_ports(5432))
        rabbit = (DockerContainer("rabbitmq:4.1-management-alpine")
                  .with_env("RABBITMQ_DEFAULT_USER", "tester")
                  .with_env("RABBITMQ_DEFAULT_PASS", password).with_exposed_ports(5672))
        self.enterContext(pg)
        self.enterContext(rabbit)
        wait_for_logs(pg, "PostgreSQL init process complete", timeout=90)
        wait_for_logs(rabbit, "Server startup complete", timeout=120)
        host, port = pg.get_container_host_ip(), str(pg.get_exposed_port(5432))
        params = dict(host=host, port=port, dbname="postgres", autocommit=True)
        with psycopg.connect(**params, user="postgres", password=password) as owner:
            migrate(owner, api_key, relay_key)
            migrate(owner, api_key, relay_key)
        key = secrets.token_hex(20)
        self.enterContext(patch.dict(os.environ, PGHOST=host, PGPORT=port, PGDATABASE="postgres",
                                     PGUSER="catalog_app", PGPASSWORD=api_key, CATALOG_INTERNAL_KEY=key))
        api = self.enterContext(TestClient(app))
        a = {"X-Tenant-Id": str(uuid4()), "X-Catalog-Key": key}
        b = a | {"X-Tenant-Id": str(uuid4())}
        info = {"title": "Jazz concert", "city": "Rabat", "category": "Music",
                "starts_at": "2030-05-04T20:00:00Z"}
        response = api.post("/tenant/events", headers=a, json=info)
        self.assertEqual(response.status_code, 201, response.text)
        event_id = response.json()["id"]
        path = "/tenant/events/" + event_id
        public = "/events/" + event_id
        moderation = "/moderation/events/" + event_id + "/"
        self.assertEqual(api.get(public).status_code, 404)
        self.assertEqual(api.get(path, headers=b).status_code, 404)
        self.assertEqual(api.put(path, headers=b, json=info).status_code, 404)
        self.assertEqual(api.delete(path, headers=b).status_code, 404)
        self.assertEqual(api.get(path, headers=a | {"X-Catalog-Key": "wrong"}).status_code, 403)
        self.assertEqual(api.post(moderation + "approve", headers=a).status_code, 409)
        self.assertEqual(api.post(path + "/tickets", headers=a, json={
            "name": "General", "price_minor": 2500, "capacity": 10}).status_code, 201)
        self.assertEqual(api.post(moderation + "approve", headers=a).status_code, 200)
        self.assertEqual(api.get(public).status_code, 200)
        self.assertEqual(api.get(path, headers=b).status_code, 404)
        filters = {"q": "jazz", "city": "rabat", "category": "music", "day": "2030-05-04"}
        self.assertEqual(api.get("/events", params=filters).json()["events"][0]["id"], event_id)
        for name, value in (("q", "football"), ("city", "Casa"), ("category", "Art"),
                            ("day", "2030-05-05")):
            self.assertFalse(api.get("/events", params=filters | {name: value}).json()["events"])
        self.assertEqual(api.post(moderation + "suspend", headers=a).status_code, 200)
        self.assertEqual(api.get(public).status_code, 404)
        self.assertEqual(api.post(path + "/cancel", headers=a).status_code, 200)
        self.assertEqual(api.post(moderation + "approve", headers=a).status_code, 409)

        broker = self.enterContext(pika.BlockingConnection(pika.ConnectionParameters(
            rabbit.get_container_host_ip(), int(rabbit.get_exposed_port(5672)),
            credentials=pika.PlainCredentials("tester", password), connection_attempts=5)))
        channel = broker.channel()
        setup(channel)
        with psycopg.connect(**params, user="catalog_relay", password=relay_key) as db:
            for kind in ("TicketTypeDefined", "EventPublished", "EventSuspended", "EventCancelled"):
                self.assertTrue(dispatch(db, channel))
                method, props, message = channel.basic_get("booking.catalog")
                self.assertEqual(method.routing_key, kind)
                envelope = json.loads(message)
                self.assertEqual(envelope["tenant_id"], a["X-Tenant-Id"])
                self.assertEqual(envelope["payload"]["event_id"], event_id)
                self.assertEqual(envelope["event_id"], props.message_id)
                self.assertIn("traceparent", props.headers)
                channel.basic_ack(method.delivery_tag)
            self.assertFalse(dispatch(db, channel))
