import json
import os
import pika
from opentelemetry import propagate


def connection():
    return pika.BlockingConnection(pika.ConnectionParameters(
        "rabbitmq", credentials=pika.PlainCredentials("eventhub", os.environ["RABBITMQ_PASSWORD"]),
        blocked_connection_timeout=10, heartbeat=120))


def setup(channel):
    channel.exchange_declare("eventhub.tickets", exchange_type="topic", durable=True)
    for name, routing in (("ticket-generator", "PaymentSucceeded"),
                          ("booking-results", "TicketsGenerated"),
                          ("booking-results", "GenerationFailed")):
        channel.queue_declare(name, durable=True)
        channel.queue_bind(name, "eventhub.tickets", routing)
    channel.confirm_delivery()


def send(channel, message):
    headers = {}
    propagate.inject(headers)
    channel.basic_publish("eventhub.tickets", message["event_type"], json.dumps(message).encode(),
                          properties=pika.BasicProperties(headers=headers, delivery_mode=2,
                          message_id=message["event_id"], content_type="application/json"),
                          mandatory=True)
