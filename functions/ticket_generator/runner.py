import json
import time
from uuid import UUID
from opentelemetry import propagate, trace

from libs.platform_common.broker import connection, setup, send
from libs.platform_common.events import EventEnvelope
from libs.platform_common.telemetry import make_tracer
from .handler import handler


def process(channel, method, props, body):
    message = json.loads(body)
    with tracer.start_as_current_span("Generate QR tickets", context=propagate.extract(props.headers or {}),
                                      kind=trace.SpanKind.CONSUMER) as span:
        try:
            handler(message)
            outcome = "TicketsGenerated"
        except Exception as exc:
            span.set_status(trace.StatusCode.ERROR, type(exc).__name__)
            outcome = "GenerationFailed"
        result = EventEnvelope(event_type=outcome, version=1, tenant_id=UUID(message["tenant_id"]),
                               payload={"stream_id": message["payload"]["stream_id"],
                                        "cause": message["event_id"]})
        send(channel, result.model_dump(mode="json"))
        channel.basic_ack(method.delivery_tag)


if __name__ == "__main__":
    tracer = make_tracer("ticket-generator").get_tracer("ticket-generator")
    while True:
        try:
            with connection() as conn:
                channel = conn.channel()
                setup(channel)
                channel.basic_qos(prefetch_count=1)
                channel.basic_consume("ticket-generator", process)
                channel.start_consuming()
        except Exception as exc:
            print(json.dumps({"error": type(exc).__name__}), flush=True)
            time.sleep(3)
