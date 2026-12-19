import os
import psycopg
from psycopg import sql


def migrate(db, password):
    with db.transaction():
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='payment_app'").fetchone():
            db.execute("CREATE ROLE payment_app LOGIN")
        db.execute(sql.SQL("ALTER ROLE payment_app NOSUPERUSER NOBYPASSRLS PASSWORD {}")
                   .format(sql.Literal(password)))
        db.execute("""
            REVOKE CREATE ON SCHEMA public FROM PUBLIC;
            CREATE TABLE IF NOT EXISTS payments (
                tenant_id uuid NOT NULL, order_id uuid NOT NULL,
                amount bigint NOT NULL CHECK(amount>=0), mode text NOT NULL,
                status text NOT NULL CHECK(status IN ('new','paid','declined','error','void','refunded')),
                PRIMARY KEY (tenant_id,order_id)
            );
            ALTER TABLE payments ENABLE ROW LEVEL SECURITY;
            ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_minor bigint
                CHECK(refund_minor BETWEEN 0 AND amount);
            GRANT UPDATE(refund_minor) ON payments TO payment_app;
            ALTER TABLE payments FORCE ROW LEVEL SECURITY;
            DROP POLICY IF EXISTS payment_scope ON payments;
            CREATE POLICY payment_scope ON payments TO payment_app
                USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
            GRANT SELECT,INSERT,UPDATE(status) ON payments TO payment_app;
        """)


if __name__ == "__main__":
    with psycopg.connect() as db:
        migrate(db, os.environ["PAYMENT_APP_PASSWORD"])
