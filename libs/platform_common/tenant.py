from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

_current: ContextVar[UUID | None] = ContextVar("tenant_id", default=None)


def tenant_id() -> UUID:
    value = _current.get()
    if value is None:
        raise RuntimeError("No active tenant")
    return value


@contextmanager
def tenant_scope(value: UUID):
    """Bind a previously authorized tenant for this request or message."""
    if not isinstance(value, UUID):
        raise TypeError("Expected tenant UUID")
    token = _current.set(value)
    try:
        yield
    finally:
        _current.reset(token)
