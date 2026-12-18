"""Exercise the real store without leaving sample orders in the database."""
from uuid import uuid4

import psycopg

from libs.platform_common.tenant import tenant_scope
from ..adapters.postgres import transaction
from ..application.streams import commit, replay
from ..domain.aggregates import OrderCreated, TicketIssued, TicketCheckedIn


def run():
    order, ticket, kind = uuid4(), uuid4(), uuid4()
    with psycopg.connect() as db, tenant_scope(uuid4()), transaction(db, rollback=True) as store:
        created = commit(store, order, 0, OrderCreated(uuid4(), kind, 1, 2500))
        issued = commit(store, ticket, 0, TicketIssued(order, kind), TicketCheckedIn(uuid4()))
        for stream in (created, issued):
            if replay(stream.key, store.load(stream.key)) != stream:
                raise RuntimeError("Replay mismatch")
            print(type(stream.state).__name__, "replayed at version", stream.version)
    print("Rolled back sample streams and outbox messages")


if __name__ == "__main__":
    run()
