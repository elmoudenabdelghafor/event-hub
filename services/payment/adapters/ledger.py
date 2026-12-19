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
                INSERT INTO payments(tenant_id,order_id,amount,mode,status) VALUES (%s,%s,%s,%s,'new')
                ON CONFLICT DO NOTHING
            """, (tenant, attempt.order, attempt.amount, attempt.mode))
            amount, mode, status, refunded = db.execute("""
                SELECT amount,mode,status,refund_minor FROM payments
                WHERE tenant_id=%s AND order_id=%s FOR UPDATE
            """, (tenant, attempt.order)).fetchone()
            if (amount, mode) != (attempt.amount, attempt.mode):
                raise Conflict
            if reverse:
                requested = amount if attempt.refund_minor is None else attempt.refund_minor
                if status == "refunded" and requested != (amount if refunded is None else refunded):
                    raise Conflict
                # A tombstone also prevents a delayed charge after cancellation.
                status = "refunded" if status in ("paid", "refunded") else "void"
                refunded = requested if status == "refunded" else 0
            elif status == "new":
                status = provider.charge(attempt)
            db.execute("UPDATE payments SET status=%s, refund_minor=%s WHERE tenant_id=%s AND order_id=%s",
                       (status, refunded, tenant, attempt.order))
            return status
