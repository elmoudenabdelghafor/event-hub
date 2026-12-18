CREATE TABLE inventory (
    tenant_id uuid NOT NULL,
    ticket_type_id uuid NOT NULL,
    event_id uuid NOT NULL,
    capacity integer NOT NULL CHECK (capacity > 0),
    available integer NOT NULL CHECK (available BETWEEN 0 AND capacity),
    PRIMARY KEY (tenant_id, ticket_type_id)
);
CREATE TABLE seat_holds (
    tenant_id uuid NOT NULL,
    order_id uuid NOT NULL,
    ticket_type_id uuid NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    expires_at timestamptz NOT NULL DEFAULT clock_timestamp() + interval '10 minutes',
    released_at timestamptz,
    PRIMARY KEY (tenant_id, order_id),
    FOREIGN KEY (tenant_id, ticket_type_id) REFERENCES inventory
);
CREATE INDEX due_holds ON seat_holds (expires_at, tenant_id) WHERE released_at IS NULL;
ALTER TABLE inventory ENABLE ROW LEVEL SECURITY;
ALTER TABLE inventory FORCE ROW LEVEL SECURITY;
ALTER TABLE seat_holds ENABLE ROW LEVEL SECURITY;
ALTER TABLE seat_holds FORCE ROW LEVEL SECURITY;
CREATE POLICY inventory_scope ON inventory TO booking_app
    USING (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid);
CREATE POLICY hold_scope ON seat_holds TO booking_app
    USING (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid);
GRANT SELECT, INSERT, UPDATE(available) ON inventory TO booking_app;
GRANT SELECT, INSERT, UPDATE(released_at) ON seat_holds TO booking_app;

-- Scheduler discovers only tenant IDs. Actual writes use the restricted tenant transaction.
CREATE FUNCTION due_tenants() RETURNS SETOF uuid
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
    SELECT DISTINCT tenant_id FROM public.seat_holds
    WHERE released_at IS NULL AND expires_at <= now()
$$;
REVOKE ALL ON FUNCTION due_tenants() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION due_tenants() TO booking_app;
