# EventHub

EventHub will let organizer companies sell tickets to attendees who share one account across organizers.

## Start the local stack

Start Docker Desktop with Linux containers and Compose v2 or later. From the repository root with Python 3.11+ run `make up` or the equivalent Windows command below.

```powershell
python scripts/local.py up
```

The first run generates an ignored .env with random local passwords. If you already have .env, fill in all values listed in .env.example. Keep the passwords for existing database volumes. The launcher builds the APIs, waits for Compose and checks both services in Jaeger and their JSON logs. It prints the trace link on success.

- [Gateway events](http://127.0.0.1:8000/api/events) lists published events. Check the X-Trace-Id response header.
- [Jaeger](http://127.0.0.1:16686) shows the gateway and Catalog spans.
- [Prometheus](http://127.0.0.1:9090/targets) scrapes itself and the collector.
- [Grafana](http://127.0.0.1:13000) uses admin and GF_SECURITY_ADMIN_PASSWORD from .env. If Windows blocks the host port, set `GRAFANA_PORT` to an available port in .env and rerun startup.

Repeat verification with `make smoke` or `python scripts/local.py smoke`. Use `docker compose ps` and `docker compose logs gateway catalog collector jaeger` to diagnose startup or trace failures. If the engine is unavailable, check free disk space and confirm `docker info` returns a server. Stop with `make down` or `python scripts/local.py down`. PostgreSQL volumes persist. Traces and dashboards are ephemeral.

## Identity and tenant onboarding

Run `python scripts/local.py up` after updating. It adds missing local identity secrets to .env and starts Supabase Auth and a separate registry. Keep these credentials with their matching volumes. Run `python scripts/local.py identity` for a self-cleaning four-role smoke test.

For manual use, run `docker compose exec gateway python -m gateway.bootstrap` and enter an unused test email and a password of 10–128 characters. This creates a platform administrator. Local accounts are automatically confirmed for development. Use test addresses only.

1. Open [Swagger UI](http://127.0.0.1:8000/docs). Call `POST /api/auth/login` with email and password. Copy the access_token into **Authorize**.
2. As platform administrator call `POST /api/tenants` with a unique company name and a new tenant admin email. Replace the password placeholder below.

```json
{
  "name": "Rabat Events",
  "config": {"branding": "Rabat Live", "fee_bps": 250, "refund_policy": "full", "channels": ["email"]},
  "admin": {"email": "organizer@example.com", "password": "<choose a unique local password>"}
}
```

3. Log in as the tenant admin and replace the Swagger authorization token. Check `GET /api/me`, update settings with `PUT /api/tenant/config` or add a staff account with `POST /api/tenant/staff`.
4. Both organizer roles can read `GET /api/tenant` and `GET /api/tenant/events`. The gateway resolves the tenant from the verified token and membership. Public `GET /api/events` remains unscoped.
5. Use `POST /api/auth/register` for a separate attendee account. Attendees cannot access organizer operations.

See [ADR-09](docs/adr/09-managed-services.md) for local limitations and deployment decisions.

## Tenant isolation and demo accounts

Run `python scripts/local.py up` to generate missing credentials and apply versioned registry migrations. The registry-migrate container should exit with code 0. The gateway runs under a separate restricted login. See [tenant context and RLS](docs/adr/02-isolation.md) and [report draft](docs/report.md).

Run `python scripts/local.py seed` or `make seed` to create Rabat Live (rabat@example.com, full refunds, 2% fee) and Casa Arts (casa@example.com, no refunds, 3.5% fee). Both demo admins use the local DEMO_ADMIN_PASSWORD in .env. Keep these accounts local. Seeding again preserves existing settings and passwords.

Use `python scripts/local.py identity` for the live two-tenant API test and `python scripts/checks.py integration` for direct SQL isolation tests in disposable containers.

## Catalog walkthrough

Use [Swagger UI](http://localhost:8000/docs) with a seeded tenant admin. Run `python scripts/local.py up` first to apply migrations. The demo seed creates organizers and leaves the event list empty until approval.

1. Call `POST /api/tenant/events` with the following draft and save its id and tenant_id.

```json
{
  "title": "Rabat Jazz Night",
  "description": "Live concert",
  "starts_at": "2030-05-04T20:00:00Z",
  "category": "Music",
  "city": "Rabat"
}
```

2. Call `POST /api/tenant/events/{key}/tickets` with `{"name":"General","price_minor":2500,"capacity":100}`. Use integer minor units. The demo assumes Moroccan dirhams, so 2500 means 25 MAD.
3. As a platform administrator, review `GET /api/moderation/tenants/{tenant}/events`. Call `POST /api/moderation/tenants/{tenant}/events/{key}/{action}` with action `approve`. The other actions are `suspend` and `remove`.
4. [Search the public catalog](http://localhost:8000/api/events?q=jazz&day=2030-05-04&city=Rabat&category=Music). The day filter is UTC. Details are available at `GET /api/events/{key}`.
5. Organizers may replace draft details with PUT, delete drafts with DELETE, or cancel using `POST /api/tenant/events/{key}/cancel`. Platform admins may block or unblock authenticated access using `PUT /api/moderation/users/{subject}/block?blocked=true` or `false`.

See [Catalog architecture and messages](docs/adr/08-search.md), [gateway OpenAPI](contracts/gateway.openapi.json) and [internal OpenAPI](contracts/catalog.openapi.json). Regenerate specs with `python -m scripts.openapi`. The relay sends approved ticket definitions and lifecycle messages to RabbitMQ. Booking consumption is pending.

## Booking replay

Run `python scripts/local.py up` to initialize the Booking database, then run `docker compose run --rm --build booking-replay`. The demo compares reconstructed Order and Ticket states and rolls back all sample data. Booking outbox delivery is pending.

See [ADR-05](docs/adr/05-event-store.md) for expected versions, event schemas and the historical price upgrade.

## Hold seats

Log in as an attendee, then copy an upcoming event ID and one of its ticket IDs from `GET /api/events`. Use **Authorize** in Swagger and send `POST /api/holds` with those IDs.

```json
{
  "event_id": "46a00ec9-847f-4d50-8776-73187ff6f924",
  "ticket_type_id": "650fc57e-18a8-4d91-9a2e-dbaeb021cc5b",
  "quantity": 2
}
```

HTTP 201 returns an order ID, ten-minute expiry, quantity and price. HTTP 409 indicates unavailable inventory or an event that has started. All holds expire automatically until payment is implemented. Each POST is a separate reservation.

Run `python -m unittest tests.integration.test_booking_store.BookingStoreTests.test_flash_sale_and_scheduled_expiry` with Docker for the 100-request test. Alternatively, with PostgreSQL tools on PATH, `python -m scripts.booking_test` creates and removes an isolated native test cluster. See [ADR-07](docs/adr/07-inventory.md) and the [Booking contract](contracts/booking.openapi.json).

## Local tests

Use an activated virtual environment. These tests run without Docker and verify the HTTP call and trace relationships with an in-memory exporter.

```sh
python -m pip install -r requirements-dev.txt
python scripts/checks.py lint
python scripts/checks.py test
```

With Docker running, use `python scripts/checks.py integration` for temporary PostgreSQL and RabbitMQ containers or `python scripts/checks.py test-report` for all levels and a Markdown summary. Testcontainers also uses its Ryuk cleanup container. No running Compose stack or .env is required. GNU Make equivalents are `make lint`, `make test`, `make integration` and `make test-report`. GitHub Actions runs lint, local tests and integration on pushes and pull requests.

Each package in `services/` separates domain rules, application use cases and ports, adapters, and bootstrap wiring. Keep shared infrastructure in `libs/platform_common`, public schemas in `contracts`, and the ticket function in `functions/ticket_generator`. The gateway handles external requests.

Bind an authorized UUID with `tenant_scope` at the request or consumer boundary. Use `EventEnvelope` for versioned messages. Apply outbox.sql in each publishing service's migrations and call `enqueue` inside the same psycopg transaction as the business write. The helper stores tracing headers. Publishing and deduplication belong to later service steps. Apply `retry` outside `timeout` only on idempotent async calls.

- [Implementation plan and gates](docs/plan.md)
- [Original assessment checklist](docs/checklist.txt)
- [Architecture decisions](docs/adr/foundations.md)
- [Evidence and traceability](docs/evidence.md)
