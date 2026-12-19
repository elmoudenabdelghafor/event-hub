"""Run inside the local gateway. Uses simulated money and synthetic accounts only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
import secrets
import time
from uuid import uuid4

import httpx
import jwt

from gateway import provider


def run():
    if os.environ["AUTH_URL"] != "http://auth:9999":
        raise RuntimeError("Requires local Supabase")
    tag = uuid4().hex
    trace_id = secrets.token_hex(16)
    created = []
    base = "http://localhost:8000/api/"
    client = httpx.Client(timeout=15, trust_env=False)

    def account(role):
        return {"email": f"{tag}-{role}@example.com", "password": secrets.token_hex(24)}

    def request(method, path, token=None, data=None, status=200, trace=False):
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if trace:
            headers["traceparent"] = f"00-{trace_id}-{tag[:16]}-01"
        r = client.request(method, base + path, json=data, headers=headers)
        if r.status_code != status:
            raise RuntimeError(f"{method} {path}: expected {status}, received {r.status_code}")
        if path.endswith(".pdf"):
            return r.content
        return r.json()

    def login(credentials):
        return request("POST", "auth/login", data=credentials)["access_token"]

    def settle(path, token, expected):
        for _ in range(160):
            receipt = request("GET", path, token)
            if receipt["status"] in ("TicketsIssued", "Failed", "Refunded", "Expired"):
                if receipt["status"] != expected:
                    raise RuntimeError(f"Expected {expected}, received {receipt['status']}")
                return receipt
            time.sleep(0.4)
        raise RuntimeError(f"Order stalled in {receipt['status']}")

    event = None
    try:
        root = account("root")
        created.append(provider.provision(provider.Credentials(**root), "platform_admin"))
        platform = login(root)
        organizer = account("admin")
        company = request("POST", "tenants", platform, {
            "name": "Checkout " + tag, "admin": organizer, "config": {"branding": "Showcase"}
        }, 201)
        created.append(company["admin_id"])
        manager = login(organizer)
        attendee = account("buyer")
        created.append(request("POST", "auth/register", data=attendee, status=201)["subject"])
        buyer = login(attendee)
        draft = request("POST", "tenant/events", manager, {
            "title": tag, "city": "Rabat", "category": "Music",
            "starts_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        }, 201)
        event = draft["id"]
        request("POST", f"tenant/events/{event}/tickets", manager,
                {"name": "General", "price_minor": 5000, "capacity": 100 if os.getenv("LOAD_FIXTURE") else 5}, 201)
        request("POST", f"moderation/tenants/{company['tenant_id']}/events/{event}/approve", platform)
        found = request("GET", f"events?q={tag}", trace=True)["events"][0]
        hold = {"event_id": event, "ticket_type_id": found["tickets"][0]["id"], "quantity": 2}
        if os.getenv("LOAD_FIXTURE"):
            import json
            print(json.dumps(dict(token=buyer, hold=hold | {"quantity": 1})), flush=True)
            input()
            return
        if os.getenv("OUTAGE_DEMO"):
            order = request("POST", "holds", buyer, hold, 201)
            path = f"orders/{order['order_id']}"
            request("POST", path + "/pay", buyer, {"mode": "success"}, 202)
            wait = time.monotonic() + 45
            while time.monotonic() < wait:
                metrics = client.get("http://booking-saga:9100/metrics").text
                if "payment_circuit_state 1.0" in metrics:
                    assert request("GET", path, buyer)["status"] == "PaymentPending"
                    print("OPEN PaymentPending", flush=True)
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Circuit did not open")
            receipt = settle(path, buyer, "TicketsIssued")
            assert len(receipt["tickets"]) == 2
            assert "payment_circuit_state 0.0" in client.get("http://booking-saga:9100/metrics").text
            print("CLOSED TicketsIssued", flush=True)
            return
        for mode, expected in [("decline", "Failed"), ("5xx", "Failed"),
                               ("timeout", "Refunded"), ("success", "TicketsIssued")]:
            tracing = mode == "success"
            order = request("POST", "holds", buyer, hold, 201, tracing)
            path = f"orders/{order['order_id']}"
            request("POST", path + "/pay", buyer, {"mode": mode}, 202, tracing)
            request("POST", path + "/pay", buyer, {"mode": mode}, 202)
            receipt = settle(path, buyer, expected)
            print(mode, receipt["status"], len(receipt["tickets"]), "tickets", flush=True)
            if not tracing and (receipt["tickets"] or not receipt["seats_released"]):
                raise RuntimeError("Failed payment retained a ticket or capacity")
        if len(receipt["tickets"]) != 2:
            raise RuntimeError("Missing tickets")
        item = receipt["tickets"][0]
        pdf = request("GET", f"{path}/tickets/{item['id']}.pdf", buyer, trace=True)
        if not pdf.startswith(b"%PDF"):
            raise RuntimeError("Invalid PDF")
        request("POST", "check-in", manager, {"code": item["code"] + "a"}, 400)

        def scan(_):
            return client.post(base + "check-in", headers={"Authorization": f"Bearer {manager}"},
                               json={"code": item["code"]}).status_code

        with ThreadPoolExecutor(2) as pool:
            if sorted(pool.map(scan, range(2))) != [200, 409]:
                raise RuntimeError("Double check-in")
        request("POST", path + "/cancel", buyer, status=409)
        active = [path]
        hold["quantity"] = 1

        def purchase():
            key = request("POST", "holds", buyer, hold, 201)["order_id"]
            url = f"orders/{key}"
            request("POST", url + "/pay", buyer, {"mode": "success"}, 202)
            settle(url, buyer, "TicketsIssued")
            return url

        def wait_for(check):
            for _ in range(100):
                if check():
                    return
                time.sleep(0.5)
            raise RuntimeError("Timed out waiting for operations")

        for policy, amount in [("partial", 2500), ("none", 0), ("full", 5000)]:
            url = purchase()
            request("PUT", "tenant/config", manager, {"branding": "Showcase",
                    "channels": ["email", "sms"], "refund_policy": policy})
            if policy == "partial":
                request("POST", url + "/cancel?expected=full", buyer, status=409)
            request("POST", url + "/cancel?expected=" + policy, buyer, status=202)
            request("POST", url + "/cancel", buyer, status=202)
            wait_for(lambda: request("GET", url, buyer)["status"] in ("Cancelled", "Refunded"))
            assert request("GET", url, buyer)["refund_minor"] == amount
        print("Verified policy changes, stale quotes and duplicate cancellation.")
        active.extend(purchase() for _ in range(2))
        reserved = request("POST", "holds", buyer, hold, 201)["order_id"]
        wait_for(lambda: any(s["sold"] == 4 and s["remaining"] == 0 and s["revenue"] == 27500
                             for s in request("GET", "tenant/sales", manager)))
        wait_for(lambda: any(m["kind"] == "confirmation" for m in request("GET", "notifications", buyer)))
        request("POST", f"tenant/events/{event}/cancel", manager)
        event = None
        for url in active:
            wait_for(lambda: request("GET", url, buyer)["status"] == "Refunded")
            final = request("GET", url, buyer)
            assert final["refund_minor"] == final["total_minor"] and not final["tickets"]
        wait_for(lambda: request("GET", f"orders/{reserved}", buyer)["status"] == "Cancelled")
        request("POST", "check-in", manager, {"code": receipt["tickets"][1]["code"]}, 409)
        wait_for(lambda: any(s["sold"] == 0 and s["remaining"] == 0 and s["revenue"] == 7500
                             for s in request("GET", "tenant/sales", manager)))
        wait_for(lambda: len([m for m in request("GET", "notifications", buyer)
                              if m["kind"] == "cancellation" and m["order_id"] == reserved]) == 2)
        print("Bulk refunds, ticket invalidation, notifications and projected net revenue verified.")
        print("PDF verified. Concurrent scans returned 200 and 409.")
        for _ in range(30):
            r = client.get("http://jaeger:16686/api/traces/" + trace_id)
            if r.is_success and r.json().get("data"):
                names = {p["serviceName"] for p in r.json()["data"][0]["processes"].values()}
                if {"gateway", "catalog", "booking", "payment", "booking-saga", "ticket-generator"} <= names:
                    address = os.getenv("JAEGER_ADDRESS", "127.0.0.1:16686")
                    print(f"Verified http://{address}/trace/{trace_id}")
                    return
            time.sleep(1)
        raise RuntimeError("Incomplete trace " + trace_id)
    finally:
        if event:
            client.post(base + f"tenant/events/{event}/cancel",
                        headers={"Authorization": f"Bearer {manager}"})
        token = jwt.encode({"role": "service_role", "exp": int(time.time()) + 60},
                           provider.secret(), algorithm="HS256")
        for subject in created:
            client.delete(f"http://auth:9999/admin/users/{subject}",
                          headers={"Authorization": f"Bearer {token}"}).raise_for_status()
        client.close()


if __name__ == "__main__":
    run()
