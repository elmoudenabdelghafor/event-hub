# EventHub

Cloud Application Development | Final project

Abdelghafor

Architecture, implementation and validation

A multi-tenant ticketing platform for organizer companies and attendees

### Reading guide

Chapters 1 and 2 define the problem and acceptance criteria. Chapters 3 and 4 connect architecture decisions to code and tests. Chapters 5 through 7 evaluate the measurements and limitations. The appendices provide the API index, event catalog, diagrams and decision records.

## 1. Context and problem

An organizer needs to publish events, control ticket capacity and apply its own fees, branding and cancellation rules. An attendee needs one account across organizers. A shared platform reduces duplicated infrastructure while introducing a risk that an organizer can see or change another company's data. A flash sale introduces a second risk when concurrent purchases compete for the last seats.

The gateway authenticates requests and enforces tenant boundaries. Catalog supports draft creation, ticket definitions, moderation and public search. Booking coordinates seat holds, simulated payment, ticket issuance and refunds. Reporting serves organizer totals and Notification handles attendee messages.

### System context

```mermaid
flowchart LR
    Platform[Platform administrator] -->|Onboards organizers| Hub[EventHub]
    Organizer[Organizer administrator and staff] -->|Manage settings and events| Hub
    Attendee[Attendee] -->|Browse and book| Hub
    Hub --> Auth[Supabase Auth]
    Hub -.-> Payment[Simulated payment provider]
    Hub -.-> Email[Email provider]
    Hub -.-> Storage[Ticket storage]
```

### Local deployment

```mermaid
flowchart LR
    Browser --> Frontend[React and nginx]
    Frontend --> Gateway
    Gateway --> Auth[Supabase Auth]
    Auth --> AuthDB[(Identity database)]
    Gateway --> Registry[(Registry with RLS)]
    Migrate[Migration job] --> Registry
    Gateway --> Catalog
    Catalog --> Events[(Catalog and outbox)]
    Relay --> Events
    Relay --> Broker[RabbitMQ]
    Saga[Booking saga] --> Booking
    Saga --> Payments[Simulated Payment API]
    Payments --> Ledger[(Payment ledger)]
    Saga <--> Broker
    Broker <--> Generator[Ticket generator]
    Generator --> Files[(Private ticket PDFs)]
    Holds --> Files
    Gateway --> Holds[Booking API]
    Holds --> Catalog
    Holds --> Booking[(Booking inventory, holds, event store and outbox)]
    Expiry[Expiry worker] --> Booking
    Replay[Booking replay job] --> Booking
    Gateway --> Collector
    Catalog --> Collector
    Collector --> Jaeger
    Prometheus --> Collector
    Grafana --> Prometheus
    Grafana --> Jaeger
    Gateway --> Redis
    Broker --> Notification --> NotificationDB[(Deliveries)]
    Broker --> Reporting --> ReportingDB[(Journal and sales)]
    Gateway --> Reporting
    Gateway --> Notification
```

## 2. Requirements and constraints

These priorities are derived from the supplied checklist. Chapter 4 maps capabilities to working functional identifiers.

| Priority | Capability or measurable goal | Validation |
|---|---|---|
| Required | Platform admins onboard companies. Tenant admins manage configuration and staff. Attendees remain platform-wide. | Four-role API smoke test |
| Required | Zero successful unauthorized cross-tenant reads or writes in the API and SQL test cases | Two-tenant tests, missing context and reused connections |
| Required | Public discovery and organizer-specific event management | Catalog lifecycle and search tests in Step 6 |
| Required | Exactly ten successful holds for 100 simultaneous requests against ten seats | Step 8 concurrency test |
| Required | Orders and tickets replay deterministically. Settled payments correspond to issued tickets or compensation. | Replay, failure and idempotency tests |
| Required | One trace connects gateway, booking, broker and ticket function. Rebuilt reporting data matches the original hash. | Jaeger trace and projection rebuild |
| Required | Measure Booking and Payment success rates and p95 latency under baseline and flash-sale workloads | ADR 11 and Chapter 5 |
| Optional under time pressure | SMS simulation and extended moderation | Apply the checklist cut order if a gate slips |

The six-week plan assumes Docker Compose locally, simulated payments and one organizer membership per organizer account. Local auth automatically confirms development addresses. A hosted environment needs separate credentials and an email verification flow. The project uses hexagonal boundaries and service-owned storage. See [tenant flow](adr/02-isolation.md) and the [evidence register](evidence.md).


## 3. Solution design

### Cloud model and service boundaries

EventHub offers software as a service to organizer companies. Customers provision staff, inventory and branding on demand. HTTP access supports browser and mobile clients. Pooling the application and databases reduces idle cost. Queue-backed ticket generation can scale separately from HTTP traffic, and request counters make consumption measurable. The local Compose deployment demonstrates these boundaries on one host. Elastic scaling, multi-zone recovery and usage billing require infrastructure beyond the demonstration.

The gateway owns access decisions and the organizer registry. Catalog owns event definitions and moderation. Booking owns availability and the order lifecycle. Payment isolates provider credentials and idempotent settlement. Notification owns delivery attempts. Reporting owns disposable queries. These boundaries isolate failure and change at the cost of more operating processes. A modular monolith would reduce startup costs for a smaller team.

HTTP provides immediate answers for admission, discovery and seat reservations. Broker messages let ticket generation and reporting complete after the buyer's request. The gateway authenticates requests once and replaces user-supplied routing headers. Each service owns a PostgreSQL database. No business transaction spans databases. An outbox commits publication intent with the business change. Publisher confirms and consumer deduplication address redelivery.

### Consistency and patterns

The State pattern rejects illegal order transitions during both execution and replay. Booking's repository and stream ports isolate the domain from PostgreSQL. Payment adapters isolate HTTP and the simulator. Decorators implement circuit breaking and pending fallback. Refund strategies convert the tenant's policy into an integer amount. The function runs only when a successful payment needs PDFs. Deterministic object keys make duplicate execution safe.

Supabase Auth manages identity. The storage adapter supports private S3-compatible objects and the email adapter supports Resend. Local tests use GoTrue, mounted ticket files and simulated delivery. Cloud credentials, sender verification and hosted service availability remain deployment responsibilities.

### Multi-tenancy extension

One attendee can purchase from many companies. Tenant-specific operations use the signed organizer role and an active membership. A hold resolves the tenant through Catalog. Transaction-local PostgreSQL policies limit reads and writes. Restricted buyer functions expose only owned records. Scoped SQL and forged-header tests guard separate boundaries. Schema-per-tenant would increase migration work. Dedicated databases per company would improve noisy-neighbor isolation at greater cost.

Redis limits each organizer company to 600 authenticated organizer requests per minute and 5,000 writes per day. Hold requests allow 180 per buyer and 300 per company per minute. A company may request 10,000 seat units per daily window. These are first-use fixed windows. Rejected attempts can consume quota. Catalog and Booking still enforce actual capacity. A Redis failure returns 503 on protected paths.

### Twelve-factor review

|Factor|Implementation and operating limit|
|---|---|
|Codebase|One Git repository versions services, migration jobs and contracts together.|
|Dependencies|Pinned Python packages and npm lockfile define build inputs.|
|Config|Generated local environment supplies credentials and ports. Production needs a secret manager.|
|Backing services|Connection settings attach databases and providers. Some internal Compose DNS names remain fixed.|
|Build, release, run|Images package code. Compose combines images and configuration at deployment.|
|Processes|Durable state lives in stores. The process-local breaker resets on restart.|
|Port binding|Uvicorn exposes HTTP. The browser enters through nginx.|
|Concurrency|Separate web, worker and scheduler processes can be sized independently.|
|Disposability|Retries tolerate worker restarts. In-flight work can repeat after interruption.|
|Development parity|PostgreSQL and RabbitMQ run locally and in integration tests. Provider adapters differ.|
|Logs|HTTP records go to stdout with route and trace ID.|
|Admin processes|Migrations, replay and seed scripts run separately from request handling.|

### Resilience, observability and migration

An unreachable payment provider leaves an order pending. Retrying with the same order identifier prevents a second capture. An ambiguous read timeout triggers compensation. A failed reversal can delay inventory reuse. The reporting journal, cancellation workflow and replay checks are described in Appendix C. ADRs 10 and 11 specify timing budgets and indicators. ADR 12 moves reads first, migrates inventory with Booking and cuts payment over last to contain financial risk.

## 4. Implementation and traceability

FastAPI supplies validated HTTP contracts. PostgreSQL provides atomic seat updates, row locks and tenant policies. RabbitMQ handles durable delivery and Redis provides atomic quotas. OpenTelemetry propagates trace headers through HTTP and AMQP. React renders role-specific screens. The shared library supplies infrastructure without service domain dependencies.

The hardest race involves a final seat, a payment and a competing cancellation. Booking serializes payment, issuance, expiry and admission against the hold row. An event-level lock fences new allocations during bulk cancellation. A stream position constraint rejects concurrent appends. Limiting payment timeouts matters because the dispatcher holds a lock during the provider call.

The functional identifiers below are a working mapping of the assessment checklist. A separate numbered specification was unavailable.

|Requirement|Decision and implementation|Evidence|
|---|---|---|
|FR1 Accounts and roles|ADR 01, gateway/identity.py|identity smoke|
|FR2 Tenant onboarding and settings|ADR 02, gateway/registry.py|isolation and onboarding tests|
|FR3 Event and ticket management|ADR 08, Catalog application|catalog flow test|
|FR4 Discovery and filters|ADR 08, Catalog repository|search integration|
|FR5 Moderation and blocking|ADR 01 and 08, gateway|four-role walkthrough|
|FR6 Reserve and expire seats|ADR 07, Booking inventory|100-request race|
|FR7 Checkout and settlement|ADR 06 and 10, saga worker|checkout and outage scripts|
|FR8 Ticket delivery and check-in|ADR 09, ticket_generator|PDF and concurrent scans|
|FR9 Messaging|ADR 09, notification delivery|retry and deduplication tests|
|FR10 Organizer reporting|ADR 05, reporting projections|hash comparison|
|FR11 Cancellation and refunds|ADR 06, cancellation adapter|bulk and policy change tests|

## 5. Validation

### Test strategy and architecture fitness extension

Pure tests exercise state, refund arithmetic and breaker timing. Testcontainers runs PostgreSQL and RabbitMQ integration cases. OpenAPI drift tests compare six exported contracts. The four import contracts enforce service independence, inward layering, shared-library independence and domain isolation. A negative test injects a forbidden import into a temporary package copy and requires the linter to reject it. Static imports cannot detect a misrouted HTTP call, so the live walkthrough checks service behavior.

| Level | Run | Failures | Errors | Skips | Result |
|---|---:|---:|---:|---:|---|
| unit | 5 | 0 | 0 | 0 | PASS |
| catalog | 5 | 0 | 0 | 0 | PASS |
| booking | 5 | 0 | 0 | 0 | PASS |
| operations | 7 | 0 | 0 | 0 | PASS |
| checkout | 7 | 0 | 0 | 0 | PASS |
| identity | 5 | 0 | 0 | 0 | PASS |
| architecture | 5 | 0 | 0 | 0 | PASS |
| http | 2 | 0 | 0 | 0 | PASS |
| integration | 18 | 0 | 0 | 0 | PASS |


All 59 backend tests passed. All six Edge browser workflows passed, including registration and organizer onboarding through QR admission. The inventory race produced ten accepted holds and ninety rejections against ten seats. Expiry restored ten seats once. Concurrent check-in returned one 200 and one 409. A cancellation test retried a ten-order batch and observed ten reversals. The local outage stopped Payment, observed an open circuit and PaymentPending, then observed TicketsIssued after automatic recovery. Replay compared ordered sales and checkpoints under a journal lock. Three rehearsals compared identical before and after hashes. The last SHA-256 digest began with 0cc184f77189. Exact hashes are in the evidence register.

### Measured service levels

k6 issued a baseline with one virtual user per company. The flash phase used six for A and one for B. The workload used valid paid purchases and had no user declines. Latency is nearest-rank p95 in milliseconds. Payment includes polling until the ticket was observed. Each row covers all attempts in that tenant and phase.

|Window|Attempts|Booking success|Booking p95|Payment success|Payment p95|
|---|---:|---:|---:|---:|---:|
|Target| |99% or more|1500 or less|99% or more|10000 or less|
|Baseline A|10|100%|435|100%|1223|
|Baseline B|10|100%|346|100%|1227|
|Flash A|30|100%|689|100%|1872|
|Flash B|10|100%|690|100%|1100|

All four thresholds held in both phases. B's booking p95 almost doubled during A's burst. The shared gateway, broker and host are plausible sources of contention. The run does not establish causality. With ten samples, nearest-rank p95 is the maximum. These observations provide limited evidence for long-running availability.

### Distributed trace

![Jaeger booking trace](trace.png)

Trace a5df3db7978ae8504d8d4aeb78a18d17 contains 21 spans across eight services. A synthetic journey carried the same trace ID through public discovery, reservation, payment, the broker consumer and ticket generation. The checkout harness verifies the service set through Jaeger's API.

## 6. Critical discussion

All nine Prometheus targets were reachable. The three recording rules reported healthy and Grafana loaded six panels. A process can still answer HTTP when its consumer is disconnected. The operational dashboard should include queue backlog and oldest pending age before production use.

A clean clone used isolated credentials, ports and empty database volumes on the same development machine. Startup and the full rehearsal passed. This tests reproducibility on the existing Docker host. An independent machine and live managed providers remain unverified.

The strongest result is the repeatable consistency check under contention and redelivery. The largest gap is sustained operating evidence. A single local PostgreSQL host does not model regional failures. Reporting recomputes an event's history for each delivery. At scale, incremental order projections would reduce repeated reads. The journal can reproduce received facts but cannot reveal a missing upstream event.

A remote request inside a hold transaction increases lock duration. A future revision could persist a claim and reconcile its outcome outside the transaction. That introduces abandoned claims and requires an explicit recovery lease. Worker readiness should eventually include queue lag and consumer progress. Health today checks liveness and database readiness separately. Quotas reduce abuse but cannot guarantee fairness across pooled tenants.

Before public deployment, replace shared internal credentials with rotated workload identities, require verified email, remove simulated payment controls, protect telemetry endpoints, configure TLS and test backups. Synthetic dashboards and traces are safe for a local demonstration only. Review retention of buyer identifiers, ticket files and messages before storing real attendee data.

## 7. Conclusion

EventHub demonstrates the full path from company onboarding to ticket admission, refunds and replay. The local experiments support the seat-allocation and idempotency design and expose measurable cross-tenant contention. Longer workloads, broker recovery tests and hosted-provider verification are the next steps toward a production deployment.
