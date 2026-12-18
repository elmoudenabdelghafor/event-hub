import psycopg
from libs.platform_common.tenant import tenant_id


class Conflict(Exception):
    pass


class PostgresLedger:
    def settle(self, attempt, provider, reverse):
        tenant = tenant_id()
        with psycopg.connect(connect_timeout=4) as db:
            db.execute("SELECT set_config('app.tenant_id',%s,true)", (str(tenant),))
            db.execute("""
                INSERT INTO payments VALUES (%s,%s,%s,%s,'new')
                ON CONFLICT DO NOTHING
            """, (tenant, attempt.order, attempt.amount, attempt.mode))
            amount, mode, status = db.execute("""
                SELECT amount,mode,status FROM payments
                WHERE tenant_id=%s AND order_id=%s FOR UPDATE
            """, (tenant, attempt.order)).fetchone()
            if (amount, mode) != (attempt.amount, attempt.mode):
                raise Conflict
            if reverse:
                # A tombstone also prevents a delayed charge after cancellation.
                status = "refunded" if status in ("paid", "refunded") else "void"
            elif status == "new":
                status = provider.charge(attempt)
            db.execute("UPDATE payments SET status=%s WHERE tenant_id=%s AND order_id=%s",
                       (status, tenant, attempt.order))
            return status
