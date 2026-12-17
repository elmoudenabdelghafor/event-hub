"""At-least-once relay with publisher confirms. Consumers deduplicate by event_id."""
import json
import os
import time

import pika
import psycopg


def dispatch(db, channel):
    with db.transaction():
        row = db.execute("SELECT event_id,envelope,headers FROM outbox "
                         "WHERE published_at IS NULL ORDER BY sequence LIMIT 1 FOR UPDATE").fetchone()
        if not row:
            return False
        key, envelope, headers = row
        channel.basic_publish(
            exchange="eventhub.catalog", routing_key=envelope["event_type"],
            body=json.dumps(envelope).encode(), mandatory=True,
            properties=pika.BasicProperties(content_type="application/json", headers=headers,
                                            message_id=str(key), delivery_mode=2))
        db.execute("UPDATE outbox SET published_at=now() WHERE event_id=%s", (key,))
        return True


def setup(channel):
    channel.exchange_declare("eventhub.catalog", exchange_type="topic", durable=True)
    channel.queue_declare("booking.catalog", durable=True)
    channel.queue_bind("booking.catalog", "eventhub.catalog", "#")
    channel.confirm_delivery()


def run():
    params = pika.ConnectionParameters("rabbitmq", credentials=pika.PlainCredentials(
        "eventhub", os.environ["RABBITMQ_PASSWORD"]), blocked_connection_timeout=10)
    while True:
        try:
            with pika.BlockingConnection(params) as broker, psycopg.connect(autocommit=True) as db:
                channel = broker.channel()
                setup(channel)
                while True:
                    if not dispatch(db, channel):
                        broker.sleep(1)
        except (pika.exceptions.AMQPError, psycopg.Error, OSError) as exc:
            print(json.dumps({"service": "catalog-relay", "error": type(exc).__name__}), flush=True)
            time.sleep(3)


if __name__ == "__main__":
    run()
