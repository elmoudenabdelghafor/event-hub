import json
import time
from uuid import UUID

from opentelemetry import propagate, trace
import psycopg
from prometheus_client import Counter, Gauge, start_http_server
from ..application.resilience import CircuitBreaker, PendingFallback, Deferred, backoff

from libs.platform_common.broker import connection, setup, send
from libs.platform_common.telemetry import make_tracer
from libs.platform_common.tenant import tenant_scope
from ..adapters.checkout import advance, finish, recover
from ..adapters.postgres import transaction
from ..adapters.operations import relay, prepare
from ..adapters.payments import Payments

tracer = make_tracer("booking-saga").get_tracer("saga")


circuit = Gauge("payment_circuit_state", "0 closed, 1 open, 2 half-open")
deferred = Counter("payment_deferred", "Durable retries scheduled")


def observe(state):
    circuit.set({"closed": 0, "open": 1, "half_open": 2}[state])
    print(json.dumps({"payment_circuit": state}), flush=True)


payments = PendingFallback(CircuitBreaker(Payments(), observe))


def dispatch(db, channel, tenant):
    with tenant_scope(tenant), transaction(db) as store:
        recover(store)
        row = db.execute("""
            SELECT event_id,envelope,headers,attempts FROM outbox WHERE published_at IS NULL
            AND (retry_at IS NULL OR retry_at<=now())
            AND envelope->>'event_type' IN ('PaymentPending','PaymentSucceeded','CompensationRequested')
            ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
        """).fetchone()
        if not row:
            return False
        key, message, headers, attempts = row
        with tracer.start_as_current_span(message["event_type"], context=propagate.extract(headers)):
            try:
                advance(store, message, payments, lambda m: send(channel, m))
            except Deferred:
                db.execute("""UPDATE outbox SET attempts=attempts+1,
                           retry_at=now()+%s*interval '1 second' WHERE event_id=%s""",
                           (backoff(attempts), key))
                deferred.inc()
                return True
            db.execute("UPDATE outbox SET published_at=now() WHERE event_id=%s", (key,))
        return True


def work(db, channel):
    method, props, body = channel.basic_get("booking-results")
    if method:
        result = json.loads(body)
        with tracer.start_as_current_span(result["event_type"], kind=trace.SpanKind.CONSUMER,
                                          context=propagate.extract(props.headers or {})):
            with tenant_scope(UUID(result["tenant_id"])), transaction(db) as store:
                finish(store, result)
        channel.basic_ack(method.delivery_tag)
    busy = bool(method)
    for (tenant,) in db.execute("SELECT * FROM work_tenants()").fetchall():
        try:
            busy |= dispatch(db, channel, tenant)
        except Exception as exc:
            print(json.dumps({"dispatch_error": type(exc).__name__}), flush=True)
            if not channel.is_open:
                raise
    return busy


if __name__ == "__main__":
    start_http_server(9100)
    while True:
        try:
            with connection() as broker, psycopg.connect(autocommit=True) as db:
                channel = broker.channel()
                setup(channel)
                prepare(channel)
                while True:
                    if not (work(db, channel) | relay(db, channel)):
                        broker.sleep(0.3)
        except Exception as exc:
            print(json.dumps({"worker_error": type(exc).__name__}), flush=True)
            time.sleep(2)
