# Foundation decisions · 15 December 2026

These decisions guide implementation. The infrastructure is still pending.

## ADR-01 · Organizer tenancy

An organizer company owns its events, policies, staff and branding. Attendees have platform accounts because one person can buy across companies. Resolve the authorized company per operation. An attendee account alone grants no staff access. Platform administration requires explicit authorization and audit records.

## ADR-02 · Pooled tenant data

Within each service database, tenant records carry tenant_id. Use tenant-scoped keys and PostgreSQL row-level security with a restricted application role and forced policies. The database adapter sets tenant context locally inside each transaction. Missing context must deny access. Test pooled connection reuse.

Pooling keeps migrations manageable but shares compute and increases the impact of policy mistakes. Separate schemas multiply migrations and require careful schema selection. Dedicated databases offer stronger isolation at a higher provisioning and connection cost. Reconsider dedicated databases for regulated tenants.

## ADR-03 · Stack

Python and FastAPI support typed HTTP handlers and OpenAPI generation. PostgreSQL provides transactional outboxes, row policies and conditional inventory updates. RabbitMQ supports asynchronous delivery and dead letters. Redis will hold short-lived quota counters. OpenTelemetry propagates request context, Jaeger displays traces, Prometheus records service metrics and Grafana displays SLOs. Running this stack locally increases memory use, so measure startup during the clean-clone check.

## ADR-04 · Ownership

Use one logical database and restricted login per service. Step 2 uses five local PostgreSQL containers to isolate storage and restarts at the cost of extra memory. The stubs have no database credentials. Provision restricted logins with the migrations. Catalog owns events and ticket definitions. Booking owns inventory, holds, orders, tickets and saga state. Payment owns attempts and refunds. Notification owns delivery records. Reporting owns disposable projections and checkpoints. Decide registry ownership in Step 4.

Exchange versioned messages or use public APIs. No cross-service imports, SQL joins or shared domain objects. This permits independent changes at the cost of eventual consistency and explicit compensation.
