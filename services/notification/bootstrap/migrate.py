import psycopg
from libs.platform_common.consumer import provision, protect


def schema(db):
    provision(db)
    db.execute("""
        CREATE TABLE IF NOT EXISTS deliveries (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL,
            order_id uuid NOT NULL, buyer uuid NOT NULL, kind text NOT NULL, channel text NOT NULL,
            body text NOT NULL, due timestamptz NOT NULL, starts timestamptz,
            state text NOT NULL DEFAULT 'pending', attempts integer DEFAULT 0,
            updated_at timestamptz DEFAULT now(), UNIQUE(tenant_id,order_id,kind,channel));
        CREATE INDEX IF NOT EXISTS pending ON deliveries(due) WHERE state='pending';
        GRANT UPDATE(state,attempts,due,updated_at) ON deliveries TO consumer_app;
        CREATE OR REPLACE FUNCTION next_tenant() RETURNS SETOF uuid
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT tenant_id FROM public.deliveries WHERE state='pending' AND due<=now()
            ORDER BY due LIMIT 1
        $$;
        CREATE OR REPLACE FUNCTION inbox(subject uuid)
        RETURNS TABLE(order_id uuid,kind text,channel text,body text,state text,sent_at timestamptz)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT order_id,kind,channel,body,state,updated_at FROM public.deliveries
            WHERE buyer=subject AND state IN ('sent','simulated') ORDER BY updated_at DESC LIMIT 50
        $$;
        REVOKE ALL ON FUNCTION next_tenant(),inbox(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION next_tenant(),inbox(uuid) TO consumer_app;
    """)
    protect(db, "deliveries")


if __name__ == "__main__":
    with psycopg.connect() as db:
        schema(db)
