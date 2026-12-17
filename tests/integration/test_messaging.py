import json
from pathlib import Path
import secrets
import unittest
from uuid import uuid4

import pika
import psycopg
from opentelemetry.sdk.trace import TracerProvider
from testcontainers.core.container import DockerContainer
from testcontainers.core.waiting_utils import wait_for_logs

from libs.platform_common.events import EventEnvelope
from libs.platform_common.outbox import enqueue
from libs.platform_common.tenant import tenant_scope


class MessagingTests(unittest.TestCase):
    def test_transaction_and_delivery(self):
        password = secrets.token_hex(20)
        postgres = (DockerContainer("postgres:16-alpine")
                    .with_env("POSTGRES_PASSWORD", password).with_exposed_ports(5432))
        rabbit = (DockerContainer("rabbitmq:4.1-management-alpine")
                  .with_env("RABBITMQ_DEFAULT_USER", "tester")
                  .with_env("RABBITMQ_DEFAULT_PASS", password).with_exposed_ports(5672))

        with postgres, rabbit, tenant_scope(uuid4()):
            wait_for_logs(postgres, "PostgreSQL init process complete", timeout=90)
            wait_for_logs(rabbit, "Server startup complete", timeout=120)
            with psycopg.connect(host=postgres.get_container_host_ip(),
                                 port=postgres.get_exposed_port(5432), user="postgres",
                                 password=password, autocommit=True) as db:
                db.execute(Path("libs/platform_common/outbox.sql").read_text())
                event = EventEnvelope(event_type="Example", version=1, payload={"n": 1})
                with self.assertRaises(RuntimeError):
                    enqueue(db, event)
                with db.transaction(), tenant_scope(uuid4()), self.assertRaises(ValueError):
                    enqueue(db, event)
                with db.transaction(force_rollback=True):
                    enqueue(db, event)
                self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone(), (0,))
                tracer = TracerProvider().get_tracer("test")
                with db.transaction(), tracer.start_as_current_span("write") as span:
                    enqueue(db, event)
                body, headers = db.execute("SELECT envelope, headers FROM outbox").fetchone()
                self.assertIn(format(span.get_span_context().trace_id, "032x"),
                              headers["traceparent"])

            params = pika.ConnectionParameters(
                rabbit.get_container_host_ip(), int(rabbit.get_exposed_port(5672)),
                credentials=pika.PlainCredentials("tester", password),
                connection_attempts=5, retry_delay=1)
            with pika.BlockingConnection(params) as broker:
                channel = broker.channel()
                queue = channel.queue_declare("", exclusive=True).method.queue
                channel.confirm_delivery()
                channel.basic_publish("", queue, json.dumps(body).encode(),
                                      pika.BasicProperties(headers=headers), mandatory=True)
                method, props, data = channel.basic_get(queue)
                self.assertIsNotNone(method)
                self.assertEqual(EventEnvelope.model_validate_json(data), event)
                self.assertEqual(props.headers, headers)
                channel.basic_ack(method.delivery_tag)
