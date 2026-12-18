REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE TABLE booking_events (
    tenant_id uuid NOT NULL,
    stream_id uuid NOT NULL,
    position bigint NOT NULL CHECK (position > 0),
    event_id uuid NOT NULL UNIQUE,
    kind text NOT NULL,
    schema_version integer NOT NULL CHECK (schema_version > 0),
    payload jsonb NOT NULL,
    occurred_at timestamptz NOT NULL,
    PRIMARY KEY (tenant_id, stream_id, position)
);
ALTER TABLE booking_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE booking_events FORCE ROW LEVEL SECURITY;
CREATE POLICY stream_scope ON booking_events TO booking_app
    USING (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid)
    WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid);
GRANT SELECT, INSERT ON booking_events TO booking_app;

ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE outbox FORCE ROW LEVEL SECURITY;
CREATE POLICY message_scope ON outbox FOR INSERT TO booking_app
    WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid
                AND tenant_id = (envelope->>'tenant_id')::uuid);
GRANT INSERT ON outbox TO booking_app;
