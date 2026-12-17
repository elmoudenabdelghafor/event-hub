# EventHub

EventHub will let organizer companies sell tickets to attendees who share one account across organizers.

## Start the local stack

Start Docker Desktop with Linux containers and Compose v2 or later. From the repository root with Python 3.11+ run `make up` or the equivalent Windows command below.

```powershell
python scripts/local.py up
```

The first run generates an ignored .env with random local passwords. If you already have .env, fill in all values listed in .env.example. Keep the passwords for existing database volumes. The launcher builds the APIs, waits for Compose and checks both services in Jaeger and their JSON logs. It prints the trace link on success.

- [Gateway events](http://127.0.0.1:8000/api/events) returns an empty Catalog listing for Step 2. Check the X-Trace-Id response header.
- [Jaeger](http://127.0.0.1:16686) shows the gateway and Catalog spans.
- [Prometheus](http://127.0.0.1:9090/targets) scrapes itself and the collector.
- [Grafana](http://127.0.0.1:13000) uses admin and GF_SECURITY_ADMIN_PASSWORD from .env. If Windows blocks the host port, set `GRAFANA_PORT` to an available port in .env and rerun startup.

Repeat verification with `make smoke` or `python scripts/local.py smoke`. Use `docker compose ps` and `docker compose logs gateway catalog collector jaeger` to diagnose startup or trace failures. If the engine is unavailable, check free disk space and confirm `docker info` returns a server. Stop with `make down` or `python scripts/local.py down`. PostgreSQL volumes persist. Traces and dashboards are ephemeral.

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
