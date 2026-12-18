ALTER TABLE seat_holds ADD COLUMN checkout boolean NOT NULL DEFAULT false;
ALTER TABLE seat_holds ADD COLUMN issuance_deadline timestamptz;
GRANT UPDATE(checkout,issuance_deadline) ON seat_holds TO booking_app;

CREATE FUNCTION order_scope(key uuid, attendee uuid) RETURNS uuid
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT tenant_id FROM public.booking_events
    WHERE stream_id=key AND position=1 AND kind='OrderCreated'
      AND payload->>'attendee_id'=attendee::text
$$;
CREATE INDEX order_lookup ON booking_events(stream_id) WHERE position=1;
CREATE OR REPLACE FUNCTION due_tenants() RETURNS SETOF uuid
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT DISTINCT tenant_id FROM public.seat_holds
    WHERE released_at IS NULL AND NOT checkout AND expires_at<=now()
$$;
CREATE FUNCTION work_tenants() RETURNS SETOF uuid
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
    SELECT tenant_id FROM public.outbox WHERE published_at IS NULL
      AND envelope->>'event_type' IN ('PaymentPending','PaymentSucceeded','CompensationRequested')
    UNION SELECT tenant_id FROM public.seat_holds WHERE issuance_deadline<=now()
$$;
REVOKE ALL ON FUNCTION order_scope(uuid,uuid), work_tenants() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION order_scope(uuid,uuid), work_tenants() TO booking_app;
GRANT SELECT,UPDATE(published_at) ON outbox TO booking_app;
CREATE POLICY scoped_dispatch ON outbox FOR SELECT TO booking_app
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE POLICY scoped_publish ON outbox FOR UPDATE TO booking_app
    USING (tenant_id=nullif(current_setting('app.tenant_id',true),'')::uuid);
