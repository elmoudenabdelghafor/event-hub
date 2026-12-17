# Evidence register

| Requirement | Decision | Implementation | Evidence |
|---|---|---|---|
| Service decomposition | ADR-04 | services/* | tests/test_architecture.py checks package layout and direct imports |
| Tenant isolation | ADR-01, ADR-02 | Planned Steps 4–5 | Pending API and database tests |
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

## Requirements mapping

The supplied checklist references FR1–FR11 without their definitions. Add one row per official requirement when the wording is available. Record its ADR, code path, test and result. For each measurable quality requirement include the target, workload, observed value and evidence location.
