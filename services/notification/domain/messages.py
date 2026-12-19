from datetime import datetime, timedelta


def schedule(message):
    kind, data = message["event_type"], message["payload"]
    title = data["info"].get("title", "your event")
    now = datetime.fromisoformat(message["occurred_at"])
    if kind == "TicketsIssued":
        yield "confirmation", now, f"Your {data['quantity']} ticket(s) for {title} are ready in My tickets."
        if data["info"].get("starts_at"):
            start = datetime.fromisoformat(data["info"]["starts_at"])
            remind = start - timedelta(days=1)
            if remind > now:
                yield "reminder", remind, f"{title} starts at {start.isoformat()}. Bring your QR code."
    elif kind == "OrderCancelled" or data["data"].get("cancelled"):
        refund = data["data"].get("refund_minor", 0)
        yield "cancellation", now, f"Order for {title} cancelled. Refund {refund/100:.2f} MAD."
