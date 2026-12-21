# EventHub

EventHub lets organizer companies sell tickets to attendees who share one account across organizers.

## Start the local stack

Start Docker Desktop with Linux containers and Compose v2 or later. From the repository root with Python 3.11+ run `make up` or the equivalent Windows command below.

```powershell
python scripts/local.py up
```

The first run generates an ignored .env with random local passwords. If you already have .env, fill in all values listed in .env.example. Keep the passwords for existing database volumes. The launcher builds the APIs, waits for Compose and checks both services in Jaeger and their JSON logs. It prints the trace link on success.

- [Gateway events](http://127.0.0.1:8000/api/events) lists published events. Check the X-Trace-Id response header.
- [Jaeger](http://127.0.0.1:16686) shows the gateway and Catalog spans.
- [Prometheus](http://127.0.0.1:9090/targets) scrapes the six HTTP applications, saga dispatcher, collector and itself.
- [Grafana](http://127.0.0.1:13000) uses admin and GF_SECURITY_ADMIN_PASSWORD from .env. If Windows blocks the host port, set `GRAFANA_PORT` to an available port in .env and rerun startup.

Repeat verification with `make smoke` or `python scripts/local.py smoke`. Use `docker compose ps` and `docker compose logs gateway catalog collector jaeger` to diagnose startup or trace failures. If the engine is unavailable, check free disk space and confirm `docker info` returns a server. Stop with `make down` or `python scripts/local.py down`. PostgreSQL volumes persist. Traces and dashboards are ephemeral.

## Website

Open [EventHub](http://localhost:5173) after startup. On a fresh installation, run `python scripts/local.py seed` once to create two local organizer accounts and 13 published demonstration events. Repeated seeding skips existing titles. Never run the local showcase seed against a hosted catalog.

Use Discover to browse featured events and filter upcoming dates in Morocco time. Prices use MAD. Click a card for ticket information. Hearts save events in this browser, separately for guests and each signed-in account. Sign up creates an attendee and immediately signs in. Log in also supports existing organizer and platform accounts. A tab keeps its token in session storage until expiry or logout. Logout clears this tab.

### Dashboard walkthrough

Open [Dashboard](http://localhost:5173/dashboard) after signing in. Each role sees its own workspace.

- **Attendee** — Open an event, select Get tickets, choose a quantity and reserve seats. The countdown uses the deadline returned by Booking. Choose a simulated payment outcome. Open My tickets to resume a reservation, check an order, display its QR codes or download individual PDFs. New orders record the event title, city, time and ticket label at reservation time. Older orders may show only their IDs.
- **Organizer** — Use the demo accounts below. Create and edit drafts, add ticket types, cancel events and monitor sales and scans. Times entered in the editor use the displayed browser time zone. Event listings display Morocco time. Staff can manage events and scan admissions. Tenant admins can also edit settings, create staff accounts and revoke membership. Removing access leaves the underlying auth account intact.
- **Entry desk** — On Check-in, choose an image containing one QR code, allow the browser camera on localhost or HTTPS, or paste the copied code. Confirm admission once. A second attempt is rejected. Scanning an image expects PNG/JPEG, not the whole PDF.
- **Platform administrator** — Use the bootstrap command below to create a local operator. Onboard organizations, filter event reviews by company, approve drafts that have tickets, suspend or remove listings, and block or unblock other accounts.

Reporting updates organizer totals asynchronously. Net revenue includes the retained portion of cancelled purchases, before platform fees. Remaining capacity subtracts reservations and sales. A cancelled event has zero available seats.

### Notifications, cancellation and replay

- Open My tickets and expand Recent messages. Local email and SMS appear as simulated deliveries. A reminder is scheduled 24 hours before the event for orders placed before that cutoff. For optional live email, configure RESEND_API_KEY and EMAIL_FROM with a verified sender and recreate Notification. Leave both unset for local demos and tests.
- Open a reservation to release it. Open an unused confirmed order before the event starts to review and confirm cancellation. Organizer Settings controls full, 50% or zero refunds. Cancelling the entire event fully refunds active paid orders, including checked-in tickets.
- Run `python scripts/local.py replay` or `make replay` to rebuild Reporting. Compare the two printed SHA-256 hashes. The command rolls back a mismatch and preserves the event journal.
- See [operations and cancellation](docs/operations.md) for delivery retries, schemas, replay boundaries and the process diagram.

To repeat the complete browser scenario, set `TEST_WORKSPACES=1` in the frontend terminal and run `npm test -- roles.spec.ts` with the local stack running. This test creates local synthetic accounts, an organization, a listing, orders and ticket artifacts. It removes the temporary platform operator and cancels the test event on success. Other test records remain.

Compose builds the React and TypeScript app with Vite and serves it through nginx. Requests to /api go to the gateway over the Compose network. Set FRONTEND_PORT in .env to change the website port. To develop with hot reload, stop only the frontend container, then run `npm ci` and `npm run dev` inside frontend with the gateway on port 8000. The production check is `npm run build`. Browser checks use `npm test` against a running seeded site. They use Edge on Windows and Playwright Chromium elsewhere. Set TEST_REGISTRATION=1 to create a synthetic local attendee for login tests. [Photo sources](frontend/PHOTOS.md).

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

Use [Swagger UI](http://localhost:8000/docs) with a seeded tenant admin. Run `python scripts/local.py up` first to apply migrations. The seed publishes local samples. New drafts require approval.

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

Run `python scripts/local.py up` to initialize the Booking database, then run `docker compose run --rm --build booking-replay`. The demo compares reconstructed Order and Ticket states and rolls back all sample data. Checkout messages are now dispatched by the Booking saga worker.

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

HTTP 201 returns an order ID, ten-minute expiry, quantity and price. HTTP 409 indicates unavailable inventory or an event that has started. Each POST is a separate reservation of 1–100 seats. Start payment before expiry.

Run `python -m unittest tests.integration.test_booking_store.BookingStoreTests.test_flash_sale_and_scheduled_expiry` with Docker for the 100-request test. Alternatively, with PostgreSQL tools on PATH, `python -m scripts.booking_test` creates and removes an isolated native test cluster. See [ADR-07](docs/adr/07-inventory.md) and the [Booking contract](contracts/booking.openapi.json).

## Payment, tickets and check-in

After `python scripts/local.py up`, run `python scripts/local.py checkout` or `make checkout` for an automated local demonstration. It provisions synthetic accounts and a five-seat event, checks all four simulation modes, downloads a PDF, races two scans, changes refund policies, verifies bulk cancellation and sales projections, and prints a Jaeger trace link. It deletes the test auth accounts and cancels the event. The synthetic tenant, membership, history and artifacts remain in local storage. No real money moves.

To try it manually in [Swagger](http://localhost:8000/docs), use the order ID from your hold.

1. As the attendee call `POST /api/orders/{key}/pay` with `{"mode":"success"}`. Expect 202. The order ID doubles as the payment idempotency key. Repeating the same command is safe. Changing modes requires a new order.
2. Poll `GET /api/orders/{key}` until TicketsIssued. The response contains a ticket ID and signed code for each seat. Only the buying attendee can retrieve these.
3. Download `GET /api/orders/{key}/tickets/{ticket}.pdf`. Keep the PDF and code private.
4. As the event's organizer or staff member, call `POST /api/check-in` with `{"code":"<signed code>"}`. A second scan returns 409.

The local modes `decline` and `5xx` settle as Failed. The `timeout` mode simulates a late successful charge and settles as Refunded. All three release seats. These sandbox controls must be disabled for real payments.

Ticket PDFs default to the private ticket-files volume. To use an existing private S3-compatible bucket, configure TICKET_BUCKET, TICKET_STORAGE_USER, TICKET_STORAGE_SECRET, TICKET_REGION and optionally TICKET_ENDPOINT in .env before startup. Use deployment credentials and keep TICKET_SIGNING_KEY stable. Switching storage does not migrate existing files. See [payment and ticket design](docs/adr/06-saga.md) and the [Payment API](contracts/payment.openapi.json).

## Local tests

Use an activated virtual environment. These tests run without Docker and verify the HTTP call and trace relationships with an in-memory exporter.

```sh
python -m pip install -r requirements-dev.txt
python scripts/checks.py lint
python scripts/checks.py test
```

With Docker running, use `python scripts/checks.py integration` for temporary PostgreSQL and RabbitMQ containers or `python scripts/checks.py test-report` for all levels and a Markdown summary. Testcontainers also uses its Ryuk cleanup container. No running Compose stack or .env is required. GNU Make equivalents are `make lint`, `make test`, `make integration` and `make test-report`. GitHub Actions runs lint, local tests and integration on pushes and pull requests.

Each package in `services/` separates domain rules, application use cases and ports, adapters, and bootstrap wiring. Keep shared infrastructure in `libs/platform_common`, public schemas in `contracts`, and the ticket function in `functions/ticket_generator`. The gateway handles external requests.

Bind an authorized UUID with `tenant_scope` at the request or consumer boundary. Use `EventEnvelope` for versioned messages. Apply outbox.sql in each publishing service's migrations and call `enqueue` inside the same psycopg transaction as the business write. The helper stores tracing headers. The relays use publisher confirms and the consumers handle repeated messages. Apply `retry` outside `timeout` only on idempotent async calls.

- [Implementation plan and gates](docs/plan.md)
- [Original assessment checklist](docs/checklist.txt)
- [Architecture decisions](docs/adr/foundations.md)
- [Evidence and traceability](docs/evidence.md)


## Final assessment

Read the [PDF report](docs/EventHub.pdf), [implementation evidence](docs/evidence.md), [message catalog](docs/catalog.md) and [operations guide](docs/operations.md). The [backup video](docs/booking-demo.webm) covers the synthetic buyer journey. The [Jaeger screenshot](docs/trace.png) captures a booking.

### Rehearsal

Use an isolated local stack. Leave RESEND_API_KEY and EMAIL_FROM unset. Install the development dependencies from the repository root in a Python 3.11 virtual environment. Activate it before running the scripts so the import linter is on PATH.

```powershell
python -m pip install -r requirements-dev.txt
python scripts/local.py up
python scripts/demo.py
```

The equivalent Make targets are `make up` and `make demo`. The scenario seeds two companies, creates synthetic users, verifies onboarding and isolation, buys tickets, checks the QR and downloads the PDF. Open the printed trace link in Jaeger. The script briefly stops Payment, observes pending checkout, restarts it and checks recovery. It compares replay hashes, races for the last seats and tests an intentionally forbidden import in a temporary copy. Demo events, orders and PDF artifacts persist locally. Testcontainers needs a functioning Docker engine.

| Command | Purpose |
|---|---|
| `python scripts/outage.py` | Stop and restore the local simulator. If externally interrupted, run `docker compose start payment`. |
| `python scripts/load.py` | Run the pinned k6 Docker image against two temporary tenants. This replaces docs/load-results.json. |
| `python scripts/checks.py test-report` | Run all backend levels and print the counts. |
| `python scripts/local.py replay` | Rebuild Reporting and check hashes. |

Open [Grafana operations](http://127.0.0.1:13000/d/eventhub) for rate, errors, p95, circuit state and deferred payments. Use [Prometheus targets](http://127.0.0.1:9090/targets) to diagnose missing panels. Allow at least two scrapes after traffic begins. Readiness is at /ready and liveness at /health. If host ports clash, change FRONTEND_PORT, GATEWAY_PORT, GRAFANA_PORT, JAEGER_PORT or PROMETHEUS_PORT before starting. Preserve database passwords when reusing volumes.

### Rebuild the academic report

[Read the PDF](docs/EventHub.pdf) or [download the editable project](docs/EventHub-LaTeX.zip). In Overleaf, upload the ZIP as a project, choose main.tex and compile with pdfLaTeX. All screenshots, logos and diagrams are included.

The source of the PDF is [docs/latex/main.tex](docs/latex/main.tex). The cover metadata is defined at the top of that file. The role-based guide lives in Chapters/Walkthrough.tex. The original Markdown report remains a technical reference.

Run `python scripts/report.py` from the root with Python 3.11 and either a local TeX Live installation with latexmk or Docker Desktop. The Docker path uses scripts/report.Dockerfile. A successful build replaces both the PDF and the source ZIP without starting the application.

For a new recording, install Playwright FFmpeg using `npx playwright install ffmpeg` in frontend. Set TEST_WORKSPACES and RECORD_DEMO to 1 and run `npm test -- --workers=1` against the default local stack. This creates synthetic accounts and replaces the backup video.
