CREATE TABLE IF NOT EXISTS tenants (
    id uuid PRIMARY KEY, name text NOT NULL UNIQUE, config jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS memberships (
    subject uuid PRIMARY KEY, tenant_id uuid NOT NULL REFERENCES tenants(id),
    role text NOT NULL CHECK (role IN ('tenant_admin', 'organizer_staff'))
);

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO eventhub_registry;
GRANT SELECT, INSERT, DELETE ON tenants, memberships TO eventhub_registry;
GRANT UPDATE(config) ON tenants TO eventhub_registry;

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE memberships FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_boundary ON tenants TO eventhub_registry
    USING (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY membership_boundary ON memberships TO eventhub_registry
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
