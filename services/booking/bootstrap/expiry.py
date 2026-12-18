import json
import time

import psycopg

from libs.platform_common.tenant import tenant_scope
from ..adapters.inventory import PostgresInventory
from ..adapters.postgres import transaction
from ..application.holds import expire


def sweep(db):
    total = 0
    tenants = db.execute("SELECT * FROM due_tenants()").fetchall()
    for (tenant,) in tenants:
        with tenant_scope(tenant), transaction(db) as store:
            total += expire(store, PostgresInventory(db))
    return total


if __name__ == "__main__":
    while True:
        try:
            with psycopg.connect(autocommit=True, connect_timeout=4) as db:
                count = sweep(db)
                if count:
                    print(json.dumps({"expired": count}), flush=True)
        except psycopg.Error as exc:
            print(json.dumps({"error": type(exc).__name__}), flush=True)
        time.sleep(5)
