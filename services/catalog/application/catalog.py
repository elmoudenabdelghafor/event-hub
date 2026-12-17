from typing import Protocol
from uuid import UUID, uuid4

from ..domain.event import define_ticket, require_draft, transition


class Missing(Exception):
    pass


class Repository(Protocol):
    def insert(self, event: dict): ...
    def load(self, key: UUID, *, lock: bool) -> dict | None: ...
    def save(self, event: dict): ...
    def delete(self, key: UUID): ...
    def emit(self, kind: str, payload: dict): ...
    def search(self, filters: dict) -> list[dict]: ...


class Catalog:
    """Each command runs inside one transaction supplied by the HTTP adapter."""
    def __init__(self, repo: Repository):
        self.repo = repo

    def create(self, tenant: UUID, details: dict):
        event = dict(details, id=str(uuid4()), tenant_id=str(tenant), state="draft", tickets=[])
        self.repo.insert(event)
        return event

    def get(self, key, *, lock=False):
        event = self.repo.load(key, lock=lock)
        if event is None:
            raise Missing
        return event

    def change(self, key, action, data=None):
        event = self.get(key, lock=True)
        if action == "delete":
            require_draft(event)
            self.repo.delete(key)
            return {"deleted": str(key)}
        if action == "edit":
            require_draft(event)
            event.update(data)
        elif action == "ticket":
            define_ticket(event, data)
        else:
            previous = transition(event, action)
            if action == "approve":
                if previous == "draft":
                    for ticket in event["tickets"]:
                        self.repo.emit("TicketTypeDefined", {"event_id": str(key), "ticket": ticket})
                self.repo.emit("EventPublished", {"event_id": str(key), "event": event})
            elif action == "suspend":
                self.repo.emit("EventSuspended", {"event_id": str(key)})
            else:
                self.repo.emit("EventCancelled", {"event_id": str(key), "reason": action})
        self.repo.save(event)
        return event
