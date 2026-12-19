import json
import os
import httpx
import pika

from libs.platform_common.consumer import scoped
from ..domain.messages import schedule


def consume(db, message):
    data = message["payload"]
    order = data["order_id"]
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (order,))
    for kind, due, body in schedule(message):
        if kind == "cancellation":
            db.execute("UPDATE deliveries SET state='suppressed' WHERE order_id=%s AND state='pending' "
                       "AND kind<>'cancellation'", (order,))
        elif db.execute("SELECT 1 FROM deliveries WHERE order_id=%s AND kind='cancellation'",
                        (order,)).fetchone():
            return
        for channel in ("email", "sms"):
            db.execute("""
                INSERT INTO deliveries(tenant_id,order_id,buyer,kind,channel,due,body,starts)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
            """, (message["tenant_id"], order, data["buyer"], kind, channel, due,
                  body, data["info"].get("starts_at")))


def deliver(tenant, key, buyer, channel, kind, body):
    token = os.getenv("RESEND_API_KEY") if channel == "email" else None
    headers = {"X-Ops-Key": os.environ["OPS_INTERNAL_KEY"]}
    if token:
        headers["X-Buyer"] = str(buyer)
    config = httpx.get(f"http://gateway:8000/api/internal/delivery/{tenant}",
                       headers=headers, trust_env=False, timeout=5).raise_for_status().json()
    if channel not in config["channels"]:
        return "suppressed"
    if token:
        httpx.post("https://api.resend.com/emails", timeout=8, trust_env=False,
                   headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(key)},
                   json={"from": os.environ["EMAIL_FROM"], "to": [config["email"]],
                         "subject": "EventHub " + kind, "text": body}).raise_for_status()
        return "sent"
    # The durable buyer inbox is the local email and SMS simulator.
    return "simulated"


def dispatch(db, broker, tenant):
    row = db.execute("""
        SELECT id,buyer,channel,kind,body,attempts,starts<=now() FROM deliveries
        WHERE state='pending' AND due<=now() ORDER BY due LIMIT 1 FOR UPDATE SKIP LOCKED
    """).fetchone()
    if not row:
        return False
    key, buyer, channel, kind, body, attempts, past = row
    attempts += 1
    try:
        state = ("suppressed" if past and kind == "reminder"
                 else deliver(tenant, key, buyer, channel, kind, body))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        state = "pending"
        if attempts >= 4:
            state = "dead"
            broker.queue_declare("notification.dead", durable=True)
            broker.basic_publish("", "notification.dead",
                                 json.dumps(dict(delivery=str(key), error=type(exc).__name__)).encode(),
                                 properties=pika.BasicProperties(delivery_mode=2, message_id=str(key)),
                                 mandatory=True)
    db.execute("""UPDATE deliveries SET state=%s,attempts=%s,
               due=now()+%s * interval '1 second',updated_at=now() WHERE id=%s""",
               (state, attempts, 2**attempts, key))
    return True


def tick(db, broker):
    row = db.execute("SELECT * FROM next_tenant()").fetchone()
    if row:
        with scoped(db, row[0]):
            return dispatch(db, broker, row[0])
    return False
