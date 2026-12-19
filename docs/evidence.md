# Evidence register

| Requirement | Decision | Implementation | Evidence |
|---|---|---|---|
| Service decomposition | ADR-04 | services/* | tests/test_architecture.py checks package layout and direct imports |
| Tenant isolation | ADR-01, ADR-02 | gateway/registry.py, gateway/migrations/001_registry.sql | scripts/identity_smoke.py and tests/integration/test_isolation.py passed for the registry |
| Local runtime and tracing | ADR-03 | docker-compose.yml, gateway/main.py, services/catalog/bootstrap/main.py, libs/platform_common/telemetry.py | 16 Dec 2026 · Six unittest checks passed. 17 Dec · python scripts/local.py up started all 13 services. Jaeger and both API logs shared trace 0684a03b0955deab8131531e3a1ef05c. Grafana reported database ok on port 13000. The final verification is recorded below. |

## Step 03 · 17 December 2026

Ruff passed and import-linter kept all four contracts. A temporary Booking domain import of Payment correctly broke the independence contract. The local run of `python scripts/checks.py test-report` produced the following results.

| Level | Passed | Failed or skipped |
|---|---:|---:|
| Unit | 5 | 0 |
| Architecture | 5 | 0 |
| HTTP | 2 | 0 |
| Integration | 1 | 0 |

The integration test checked transaction rollback, tenant mismatch rejection and delivery of an event with trace headers through disposable PostgreSQL and RabbitMQ containers. The test acts as the publisher. The remote was connected after this milestone.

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

## Steps 09–11 · Payment, compensation and ticket generation

[ADR-06](adr/06-saga.md) maps order transitions, the simulated ledger, the outbox, RabbitMQ and the function. The test report recorded 47 passing tests, including 15 integration tests. Ruff passed and all four architecture contracts held.

| Check | Evidence |
|---|---|
| Payment retries and late arrivals | tests/integration/test_booking_store.py verifies one provider call, payload conflict, refund replay and reverse-before-charge |
| Compensation | The same suite rejects expired holds, restores capacity once after generation failure and ignores a late successful callback |
| Ticket delivery | tests/test_checkout.py verifies deterministic PDF keys, schema guards, signature tampering and tenant binding. The S3 client is mocked |
| End to end | scripts/checkout_smoke.py returned Failed for decline and 5xx, Refunded for timeout and TicketsIssued with two PDFs for success. One PDF download was verified. Concurrent scans returned 200 and 409 |
| Trace | Local Jaeger trace d890113f190ed68ac705b7407f420ea0 included gateway, catalog, booking, booking-saga, payment and ticket-generator. The demo propagates one client trace across requests. Jaeger storage is ephemeral |

The live run used the local RabbitMQ runner and private volume. Hosted FaaS deployment and managed bucket verification remain pending.

## Frontend F1–F3

The production build runs in nginx on localhost:5173. The gateway returned 13 published events after two consecutive seed runs. Playwright in headless Edge verified search, city and category filtering, carousel navigation, event details, saving, reload persistence and removal at widths 1440, 768, 390 and 320 pixels. A separate opt-in registration test passed with a synthetic local attendee, including password mismatch handling, automatic sign-in, refresh, logout and a subsequent login. Saved IDs are browser-local. Checkout remains accessible through the API.

## Frontend F4–F7

The production build passed the four-role Edge scenario in frontend/tests/roles.spec.ts. It created an organization and staff account, edited settings, published a ticketed draft and purchased two seats. The attendee wallet preserved the order across reloads and downloaded a PDF. The organizer dashboard reported two sales totaling 360 MAD. The mobile staff view decoded an image of the actual rendered QR, admitted once and rejected the second attempt with 409. The test revoked staff access, blocked and unblocked a user, suspended the listing and removed it. Camera hardware was not exercised.

All 48 backend tests passed including 16 integration tests. The new database test checks that a different buyer sees no orders, unissued holds are excluded from sales, and a different tenant sees no sales. These figures are direct Booking queries. Step 13 will add replayable reporting projections.

## Requirements mapping

The supplied checklist references FR1–FR11 without their definitions. Add one row per official requirement when the wording is available. Record its ADR, code path, test and result. For each measurable quality requirement include the target, workload, observed value and evidence location.


## Steps 12 through 14

The local run passed 52 tests including 18 integration tests, Ruff, all four import contracts and the TypeScript/Vite production build. PostgreSQL tests covered duplicate delivery, reminder suppression, a mocked fourth-attempt dead-letter publish, tenant isolation, ten orders cancelled twice and projection replay. The Resend request was mocked. Email and SMS used local simulation in Docker.

The checkout demonstration verified all three policies on previously placed orders, a stale quote rejection, duplicate cancellation, full organizer refunds for three active orders, release of one unpaid reservation and rejection of a previously valid QR code. The dashboard showed 75 MAD retained after partial and zero-refund attendee cancellations. The local Jaeger trace ID was e31147d7d68fca8221203748ce4ea127.

Reporting replay produced identical before and after SHA-256 values of 82a3398893b438420e359c69588b9d0ee8a8b93a22c579c68965370cff24fde8. Subsequent activity changes the value. See [operations](operations.md) for the sequence, schemas and verification commands.


## Steps 15 to 20

Ruff and all four import contracts passed. The [backend results](test-results.md) contain 59 passing tests, including 18 integration cases. The circuit gauge reached 1 with the simulator stopped. The buyer observed PaymentPending. After recovery the worker logged half_open and closed, the gauge returned to zero and two tickets were issued. All nine Prometheus targets were up after recovery.

The [k6 results](load-results.json) cover 60 journeys using the windows in [ADR 11](adr/11-observability.md). The flash workload increased the observer tenant's booking p95 from 346 ms to 690 ms. All four thresholds passed for both tenants in both phases. Measurements are local and short. The [trace screenshot](trace.png) covers an eight-service journey.

Each rehearsal completed the onboarding and isolation smoke test, a successful checkout and three payment failures, a separate outage and recovery, reporting replay, the concurrent inventory race and an intentionally invalid import. All three runs ended with 13 passing rehearsal tests. The following digests were identical before and after each rebuild.

|Run|Trace|Reporting SHA-256|
|---|---|---|
|1|a5df3db7978ae8504d8d4aeb78a18d17|93f4b88209f4a0493aaf433cc9c277baae345fcb6e21301d79003815ae9f30e6|
|2|454998924704eac2c71daf2beef4cf83|43d26fd5466eb667a1807c18891752a694c8790c0da5cc800952ded31b6b4e26|
|3|39072c7bbc4c2bcd898b93966d79cc3b|0cc184f77189c85fc6297c40b2bf59da50d7592067e6a71c71752f1dd67162b5|

### Security review

- Role, membership and buyer ownership checks precede protected operations. Hold quotas use the catalog's tenant. The SQL tests exercise missing context, cross-tenant access and pooled connections.
- Request models validate IDs, quantities and prices. Gateway validation responses omit submitted values. Access logs record templated routes. Payment and email keys come from the environment. The local .env and private key files are ignored.
- Synthetic identities, mock charges and local delivery avoid external side effects. The demo buyer video uses an example.com address. The recorded order belongs to a cancelled test event.
- Shared service credentials, Compose-only network trust, unverified local email, process-local breakers and untested hosted providers limit production use. Review retention, TLS, backups, credential rotation and telemetry access before hosting.

All six Playwright tests passed in Edge with TEST_REGISTRATION and TEST_WORKSPACES enabled. They cover desktop and mobile discovery, session cleanup, organizer onboarding, moderation, purchase, download, QR admission and duplicate rejection. The [backup video](booking-demo.webm) plays at 1260 by 864 for 19.76 seconds. Grafana returned six panels for dashboard eventhub. Prometheus reported all three recording rules healthy. The GitHub Actions run for d1ee4da completed successfully.

### Clean checkout and final audit

A Git bundle of a5be815 was cloned into an empty directory on the same Windows host. Startup and the complete demo used a distinct Compose project, generated credentials, unused host ports and empty database volumes. The Python equivalents of make up and make demo passed. The run created two organizers and 13 events, exercised PaymentPending through recovery, matched both replay hashes and passed the 13 rehearsal tests. Only that temporary Docker project was removed.

The final changes resolve the Jaeger host port for checkout, validate refund policy names and defer ambiguous reversals. Checkout was repeated successfully on the primary stack. All six /ready endpoints returned 200. The service contract suite checks the six OpenAPI snapshots, shared request and response models, invalid internal credentials, unknown body fields and invalid reversal amounts. The synthetic workflow exercises live HTTP and RabbitMQ boundaries.

Hosted storage, live email, a separate clean machine, assessment submission and its receipt remain outside the local verification. The full checklist and numbered FR mapping should be reconciled with any additional course rubric.
