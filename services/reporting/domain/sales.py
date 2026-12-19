"""Fold facts by stream position so late holds cannot resurrect closed orders."""


def project(facts):
    orders, capacities, scans = {}, {}, set()
    cancelled = False
    for kind, fact in facts:
        if kind == "EventPublished":
            capacities.update({t["id"]: t["capacity"] for t in fact["event"]["tickets"]})
        elif kind == "EventCancelled":
            cancelled = True
        elif kind == "TicketCheckedIn":
            scans.add(fact["stream_id"])
        else:
            capacities[fact["ticket_type"]] = fact["capacity"]
            key = fact["order_id"]
            if key not in orders or fact["position"] > orders[key][1]["position"]:
                orders[key] = kind, fact
    sold = held = revenue = 0
    for kind, fact in orders.values():
        if kind == "TicketsIssued":
            sold += fact["quantity"]
            revenue += fact["amount"]
        elif kind == "SeatsHeld":
            held += fact["quantity"]
        elif kind == "SeatsReleased" and fact["issued"]:
            revenue += fact["amount"] - fact["data"]["refund_minor"]
    capacity = sum(capacities.values())
    remaining = 0 if cancelled else capacity - sold - held
    return capacity, remaining, sold, len(scans), revenue
