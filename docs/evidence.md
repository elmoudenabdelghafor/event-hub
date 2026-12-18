# Evidence register

| Requirement | Decision | Implementation | Evidence |
|---|---|---|---|
| Service decomposition | ADR-04 | services/* | tests/test_architecture.py checks package layout and direct imports |
| Tenant isolation | ADR-01, ADR-02 | gateway/registry.py, gateway/migrations/001_registry.sql | scripts/identity_smoke.py and tests/integration/test_isolation.py passed for the registry |
| Local runtime and tracing | ADR-03 | docker-compose.yml, gateway/main.py, services/catalog/bootstrap/main.py, libs/platform_common/telemetry.py | 16 Dec 2026 · Six unittest checks passed. 17 Dec · python scripts/local.py up started all 13 services. Jaeger and both API logs shared trace 0684a03b0955deab8131531e3a1ef05c. Grafana reported database ok on port 13000. Fresh-clone verification remains pending. |

## Step 03 · 17 December 2026

Ruff passed and import-linter kept all four contracts. A temporary Booking domain import of Payment correctly broke the independence contract. The local run of `python scripts/checks.py test-report` produced the following results.

| Level | Passed | Failed or skipped |
|---|---:|---:|
| Unit | 5 | 0 |
| Architecture | 5 | 0 |
| HTTP | 2 | 0 |
| Integration | 1 | 0 |

The integration test checked transaction rollback, tenant mismatch rejection and delivery of an event with trace headers through disposable PostgreSQL and RabbitMQ containers. The test acts as the publisher. Hosted CI is pending because no Git remote is configured.

## Step 04 · 17 December 2026

See [ADR-09](adr/09-managed-services.md), gateway/identity.py, gateway/provider.py and gateway/registry.py. Ruff passed, four import contracts held and all 17 tests passed, including four identity tests. The local Supabase smoke test (`python scripts/local.py identity`) verified login for all roles, onboarding, duplicate rejection, settings persistence, access denials, forged body rejection and tenant forwarding despite a forged header. The public trace smoke test also passed. Hosted auth and Step 5 database isolation remain unverified.

## Step 05 · Registry isolation

The existing local registry migrated successfully and a clean disposable database accepted the migration twice. All 21 tests passed, including four database isolation tests. The restricted login could not read, update, delete or insert across tenants. Missing context and connection reuse after commit and rollback were tested. The live identity smoke test confirmed that forged headers, query parameters and body fields could not redirect tenant A to tenant B. Repeated seeding skipped both previously created demo organizers. Ruff and all four import contracts passed.

## Step 06 · Catalog

[ADR-08](adr/08-search.md) covers search, lifecycle and communication. The Catalog implementation lives in services/catalog with user blocking in gateway/identity.py. The generated contracts are in contracts/*.openapi.json.

All 27 tests passed including six integration tests. tests/test_catalog.py covers domain rules, fake repository use cases and OpenAPI drift. tests/integration/test_catalog_flow.py verified PostgreSQL isolation, all search filters, moderation, cancellation and delivery of four event types to an isolated RabbitMQ queue with trace headers. The live identity script exercised gateway draft CRUD, ticket creation, denied cross-tenant access, moderator permissions and blocking an existing token. Ruff and all four import contracts passed.

## Step 07 · Booking streams

[ADR-05](adr/05-event-store.md) documents the Booking domain, application port and PostgreSQL adapter under services/booking. All 36 tests passed, including five Booking unit tests and four new PostgreSQL integration tests. Two concurrent writers produced one success and one version conflict. A simulated second outbox failure left zero rows in both tables. Replay preserved the original v1 record and reconstructed a two-seat total of 17000 centimes. The Compose demonstration replayed Order version 1 and Ticket version 2 and rolled back. Startup, tracing, lint and four import contracts passed. Inventory contention is a separate Step 08 test.

## Step 08 · Seat holds and expiry · 18 December 2026

[ADR-07](adr/07-inventory.md) describes the inventory adapter, Booking API and expiry job. All 39 tests passed including 12 integration tests on the Docker test stack. The Booking store suite also passed on isolated PostgreSQL 18. Ruff and four import contracts passed.

In tests/integration/test_booking_store.py the Booking HTTP test used a fixed Catalog response and real PostgreSQL. Of 100 simultaneous requests, 10 returned 201 and 90 returned 409. Inventory reached zero. After advancing test deadlines, two competing expiry workers released ten seats in total. The next sweep released zero. Replay showed ten expired orders and the database had 30 events and 30 outbox entries. Rollback also removed an uncommitted hold and its inventory change.

The live Compose stack started successfully. The gateway smoke test verified organizer denial and a missing-event response through Booking and Catalog. The live test did not reserve seats on a published production event.

## Requirements mapping

The supplied checklist references FR1–FR11 without their definitions. Add one row per official requirement when the wording is available. Record its ADR, code path, test and result. For each measurable quality requirement include the target, workload, observed value and evidence location.
