REVOKE CREATE ON SCHEMA public FROM PUBLIC;
ALTER TABLE outbox ADD COLUMN sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE;
CREATE TABLE events (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('draft','published','suspended','cancelled')),
    starts_at timestamptz NOT NULL,
    data jsonb NOT NULL,
    keywords tsvector GENERATED ALWAYS AS (
        to_tsvector('simple', (data->>'title') || ' ' || (data->>'description'))
    ) STORED
);
CREATE INDEX events_search ON events USING gin(keywords);
CREATE INDEX events_tenant ON events(tenant_id, starts_at);
CREATE INDEX events_calendar ON events(starts_at) WHERE state='published';
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE events FORCE ROW LEVEL SECURITY;
CREATE POLICY own_events ON events TO catalog_app
  USING (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid)
  WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid);
CREATE POLICY browse ON events FOR SELECT TO catalog_app
  USING (state='published' AND nullif(current_setting('app.tenant_id',true),'') IS NULL);
GRANT SELECT, INSERT, DELETE, UPDATE ON events TO catalog_app;
ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE outbox FORCE ROW LEVEL SECURITY;
GRANT INSERT ON outbox TO catalog_app;
CREATE POLICY enqueue ON outbox FOR INSERT TO catalog_app
  WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true),'')::uuid
              AND tenant_id = (envelope->>'tenant_id')::uuid);
GRANT SELECT, UPDATE(published_at) ON outbox TO catalog_relay;
CREATE POLICY dispatch ON outbox TO catalog_relay USING (true) WITH CHECK (true);
