# EventHub · Cloud Application Development

## 1. Context and problem

An organizer needs to publish events, control ticket capacity and apply its own fees, branding and cancellation rules. An attendee needs one account across organizers. A shared platform reduces duplicated infrastructure while introducing a risk that an organizer can see or change another company's data. A flash sale introduces a second risk when concurrent purchases compete for the last seats.

The first milestone establishes authenticated access and tenant isolation. Catalog now supports draft creation, ticket definitions, moderation and public search. Booking coordinates seat holds, simulated payment, ticket issuance and refunds. Reporting serves organizer totals and Notification handles attendee messages.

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

### Local deployment through Step 11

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
    subgraph Provisioned for later steps
        Redis
        Databases[Notification and Reporting databases]
    end
```

## 2. Requirements and constraints

These priorities are derived from the supplied checklist. Official FR1–FR11 wording is pending.

| Priority | Capability or measurable goal | Validation |
|---|---|---|
| Required | Platform admins onboard companies. Tenant admins manage configuration and staff. Attendees remain platform-wide. | Four-role API smoke test |
| Required | Zero successful unauthorized cross-tenant reads or writes in the API and SQL test cases | Two-tenant tests, missing context and reused connections |
| Required | Public discovery and organizer-specific event management | Catalog lifecycle and search tests in Step 6 |
| Required | Exactly ten successful holds for 100 simultaneous requests against ten seats | Step 8 concurrency test |
| Required | Orders and tickets replay deterministically. Settled payments correspond to issued tickets or compensation. | Replay, failure and idempotency tests |
| Required | One trace connects gateway, booking, broker and ticket function. Rebuilt reporting data matches the original hash. | Jaeger trace and projection rebuild |
| Required | Measure Booking and Payment success rates and p95 latency under baseline and flash-sale workloads | Set numeric targets before load testing in Step 16 |
| Optional under time pressure | SMS simulation and extended moderation | Apply the checklist cut order if a gate slips |

The six-week plan assumes Docker Compose locally, simulated payments and one organizer membership per organizer account. Local auth automatically confirms development addresses. A hosted environment needs separate credentials and an email verification flow. The project uses hexagonal boundaries and service-owned storage. See [tenant flow](adr/02-isolation.md) and the [evidence register](evidence.md).


## Operations and recovery

[The cancellation sequence and delivery contracts](operations.md) describe the handoff from Catalog to Booking and the independent Notification and Reporting consumers. An organizer cancellation records durable refund requests in the same transaction as the cancellation marker. The payment ledger uses the order ID to prevent duplicate reversals. This allows asynchronous recovery while the user sees a processing status.

Reporting keeps an immutable input journal and recomputes the affected event on each new fact. This simplifies out-of-order recovery at the cost of work proportional to the event history per delivery. Large events would benefit from incremental per-order snapshots. The replay check detects divergence in the derived tables. It cannot detect input events missing from the journal.
