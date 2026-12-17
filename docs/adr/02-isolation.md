# ADR-02 implementation · Registry isolation

The registry pools organizer records in two PostgreSQL tables. The registry-migrate job owns schema changes. It upgrades existing tables in place and records versions in registry_migrations. The gateway uses a non-owner login without superuser privileges or BYPASSRLS and verifies row security is active at startup. The migration job exits after applying changes.

```mermaid
sequenceDiagram
    participant C as Organizer
    participant G as Gateway
    participant P as Registry PostgreSQL
    participant S as Catalog
    C->>G: Bearer token
    G->>G: Verify JWT, bind signed tenant ID
    G->>P: Begin, set transaction-local app.tenant_id
    G->>P: Match subject, tenant and role under RLS
    P-->>G: Membership and tenant settings
    G->>P: Commit and clear database scope
    G->>S: Forward verified X-Tenant-Id and trace context
    S-->>G: Tenant-scoped response
    G-->>C: Response
```

Onboarding uses a server-generated UUID after checking the platform role. Subsequent operations use signed tenant claims checked against membership. The PostgreSQL adapter uses parameterized set_config with the local flag inside a top-level transaction. Both commit and rollback end the setting. NULLIF handles the empty value PostgreSQL may leave behind. Missing scope hides rows and prevents inserts. USING limits existing rows and WITH CHECK enforces ownership of inserted rows. See [PostgreSQL row policies](https://www.postgresql.org/docs/16/ddl-rowsecurity.html) and [transaction-local settings](https://www.postgresql.org/docs/16/functions-admin.html).

This protects against missing SQL filters. A compromised application able to execute arbitrary SQL can change the custom setting. Keep credentials internal, validate identity before binding scope and use parameterized SQL. Global uniqueness of tenant names and subjects can disclose conflicts. The login can delete rows within its scope for local smoke cleanup. Revisit grants before deployment.

Only the registry currently stores organizer business records. Supabase owns platform identity data separately. Every future tenant table, including service outboxes when installed, needs its own policies, restricted role and isolation tests.
