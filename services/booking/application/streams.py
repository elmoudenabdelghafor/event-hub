from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.aggregates import Event, Order, Ticket, evolve


class VersionConflict(Exception):
    """Reload the aggregate and reconsider the command before retrying."""


@dataclass(frozen=True)
class Record:
    position: int
    event: Event


class EventStore(Protocol):
    def load(self, key: UUID) -> list[Record]: ...
    def append(self, key: UUID, expected: int, events: list[Event]) -> int: ...


@dataclass(frozen=True)
class Stream:
    key: UUID
    version: int = 0
    state: Order | Ticket | None = None

    def apply(self, event: Event):
        return Stream(self.key, self.version + 1, evolve(self.key, self.state, event))


def replay(key: UUID, history: list[Record]) -> Stream:
    stream = Stream(key)
    for record in history:
        if record.position != stream.version + 1:
            raise ValueError("Non-contiguous event stream")
        stream = stream.apply(record.event)
    return stream


def commit(store: EventStore, key: UUID, expected: int, *events: Event) -> Stream:
    stream = replay(key, store.load(key))
    if stream.version != expected:
        raise VersionConflict(key)
    for event in events:
        stream = stream.apply(event)
    store.append(key, expected, list(events))
    return stream
