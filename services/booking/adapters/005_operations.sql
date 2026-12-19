CREATE TABLE cancelled_events (
    tenant_id uuid NOT NULL, event_id uuid NOT NULL,
    PRIMARY KEY(tenant_id,event_id)
);
ALTER TABLE cancelled_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE cancelled_events FORCE ROW LEVEL SECURITY;
CREATE POLICY cancellation_scope ON cancelled_events TO booking_app
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
GRANT SELECT,INSERT ON cancelled_events TO booking_app;
CREATE INDEX inventory_event ON inventory(tenant_id,event_id);
CREATE INDEX pending_facts ON outbox(tenant_id,created_at) WHERE published_at IS NULL;
CREATE FUNCTION fact_tenants() RETURNS SETOF uuid
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT DISTINCT tenant_id FROM public.outbox WHERE published_at IS NULL AND
 envelope->>'event_type' IN ('SeatsHeld','HoldExpired','TicketsIssued','SeatsReleased','TicketCheckedIn','OrderCancelled')
$$;
REVOKE ALL ON FUNCTION fact_tenants() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fact_tenants() TO booking_app;
