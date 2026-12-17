from uuid import uuid4


class Conflict(Exception):
    pass


def require_draft(event):
    if event["state"] != "draft":
        raise Conflict("Only drafts can be edited or deleted")


def define_ticket(event, ticket):
    require_draft(event)
    if ticket["price_minor"] < 0 or ticket["capacity"] <= 0:
        raise Conflict("Invalid ticket price or capacity")
    if any(t["name"].casefold() == ticket["name"].casefold() for t in event["tickets"]):
        raise Conflict("Ticket name already exists")
    event["tickets"].append(dict(ticket, id=str(uuid4())))


def transition(event, action):
    previous = event["state"]
    targets = {
        "approve": ({"draft", "suspended"}, "published"),
        "suspend": ({"published"}, "suspended"),
        "cancel": ({"draft", "published", "suspended"}, "cancelled"),
        "remove": ({"draft", "published", "suspended"}, "cancelled"),
    }
    allowed, state = targets[action]
    if previous not in allowed:
        raise Conflict(f"Cannot {action} a {previous} event")
    if state == "published" and not event["tickets"]:
        raise Conflict("Define a ticket type before publishing")
    event["state"] = state
    return previous
