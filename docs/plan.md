# EventHub implementation plan

Use the [assessment](checklist.txt) for individual acceptance items. Steps are ordered within each week. At each work package close, update the [evidence register](evidence.md), relevant diagrams, OpenAPI, message schemas and examples, and report sections. Save test results before ticking a gate. Stop at an unmet weekly gate.

## Week 1 · Foundations and tenancy

1. **Repository baseline (WP0).** Initialize Git, scaffold the gateway, five hexagonal services, function, contracts and tooling directories. Record ADR-01–04, ignore secrets and add example configuration. Verify package layout and demonstrate allowed and forbidden imports with unittest.
2. **Local runtime (WP0).** Pin dependencies and build gateway and Catalog health endpoints. Compose five service databases, RabbitMQ, Redis, OTel Collector, Jaeger, Prometheus and Grafana. Add health checks, make up/down, JSON stdout logs and HTTP tracing. Verify clean-clone startup and match both spans to the same logged trace ID.
3. **Shared tooling (WP0).** Add common tracing, tenant context, envelope, outbox and resilience helpers. Configure lint, import-linter, unit and Testcontainers PostgreSQL/RabbitMQ integration jobs. Wire make test, lint and test-report with counts by level. Require green CI and a failing forbidden-import fixture.
4. **Identity (WP1).** Record ADR-09 for managed authentication, storage, email and function runtime. Define registry ownership, onboard tenants with config and admin accounts. Validate signed JWTs, roles and tenant membership at the gateway. Replace untrusted tenant headers and propagate trace context. Test all four roles and forged tenant inputs.
5. **Isolation (WP1).** Migrate tenant tables and RLS policies. Set transaction-local context only in the PostgreSQL adapter. Seed two differently configured tenants via make seed. Test read/write isolation through API and SQL, missing context and connection reuse. Draft report chapters 1–2 and context, container and tenant diagrams.

**Gate** — Clean startup, trace, green CI, tenant propagation and leak tests pass.

## Week 2 · Catalog and Booking

6. **Catalog (WP2).** Model lifecycle transitions, ticket types, CRUD, moderation and user blocking through ports. Decide full-text search in ADR-08 and implement keyword, date, category and city filters. Publish EventPublished, TicketTypeDefined and EventCancelled through the outbox. Verify pure domain tests, search integration, contracts and OpenAPI. Draw the hexagonal diagram.
7. **Event sourcing (WP3).** Record ADR-05. Implement Order and Ticket streams, expected-version append, transactional outbox and snapshot-free loading. Replay historical v1 fixtures through a v2 upcaster and reject stale writes. Document schemas and per-service data models.
8. **Inventory (WP3).** Record ADR-07. Maintain state-based availability with atomic conditional updates and ten-minute holds. Coordinate holds with event append and schedule idempotent expiry. Race 100 requests for 10 seats and verify expiry restores inventory once.

**Gate** — Exactly ten successful holds, no oversell and deterministic aggregate replay.

## Week 3 · Payment and tickets

9. **Saga (WP4).** Document Booking orchestration in ADR-06. Implement Created, SeatsHeld, PaymentPending, Paid and TicketsIssued states. Add a payment adapter with success, decline, timeout and 5xx modes, idempotency keys and consumer deduplication. Verify duplicate commands never double-charge.
10. **Compensations (WP4).** Handle expiry, failure, seat release and refunds. Reconcile ambiguous payments and late replies. Test eventual paid-ticket pairing after settlement, including failed issuance. Draw success and compensation sequences.
11. **Ticket function (WP5).** Run a stateless payment-success consumer locally, propagate AMQP traces, sign tenant and ticket IDs with HMAC, store QR/PDF via BaaS and emit TicketsGenerated. Verify signatures and enforce single check-in with expected versions. Race two scans and justify FaaS in the report.

**Gate** — Search through QR delivery appears in one trace. Only one concurrent scan succeeds.

## Validation status

The [evidence register](evidence.md) records the completed local implementation, measured thresholds and rehearsals. The [report](EventHub.pdf) contains the seven chapters and appendices. The [assessment checklist](checklist.txt) distinguishes verified work from hosted deployments and course submission.

## Week 4 · Operations and recovery

12. [Implemented](operations.md) **Notifications (WP6).** Deliver confirmation, reminder and cancellation through managed email and simulated SMS. Verify duplicate suppression, retry exhaustion and dead-letter routing.
13. [Implemented](operations.md) **Reporting (WP6).** Project sales, capacity and revenue by tenant and event. Persist checkpoints and serve organizer dashboards. Implement make replay against the disposable local read model. Compare canonical hashes before and after rebuild.
14. [Implemented](operations.md) **Refunds (WP7).** Load tenant refund strategies for attendee cancellation. Coordinate organizer cancellation across orders. Test policy changes without domain edits and bulk refund retries. Draw the cancellation sequence.
15. **Resilience (WP8).** Set timeout and retry budgets, jitter and breaker thresholds in ADR-10. Decorate PaymentPort, retain pending orders and schedule retries. Script provider shutdown and recovery. Verify metrics, breaker transitions and final order state.

**Gate** — Identical replay hashes and a repeatable outage demonstration.

## Week 5 · Measurement and freeze

16. **Observability (WP9).** Define four targets and measurement windows in ADR-11 before testing. Instrument readiness, health, request rates, errors, durations and bounded tenant labels. Verify HTTP and AMQP spans into the function. Provision Prometheus rules and Grafana dashboards.
17. **Load validation (WP9).** Run baseline and single-tenant flash sales while measuring another tenant. Record Booking and Payment success rates and p95 latency, excluding user declines from payment success calculations. Save workload, SLO comparison and trace screenshots.
18. **Hardening (WP10).** Validate inputs, quotas, rate limits, secrets and PII handling. Enforce import-linter contracts for every service and demonstrate a forbidden import fails. Run the full suite and archive make test-report. Complete security review, architecture fitness and validation chapters.

**Gate** — Measurements and test evidence recorded, weaknesses documented, features frozen.

## Week 6 · Submission

19. **Report and repository.** Complete ADR-12 with Strangler Fig extraction order and rationale. Finish chapters 3–7, extensions and appendices. Audit all mandatory items including twelve factors, cloud characteristics, four applied patterns, diagrams, event map and FR/NFR evidence. Proofread the exported PDF.
20. **Rehearsal and handoff.** Finish README troubleshooting and make demo with repeatable seeding. Verify make up then make demo on a fresh machine. Rehearse onboarding, purchase, trace, outage, replay, concurrency, isolation and import failure three times. Record backup video and pre-warm containers.

**Gate** — Verify repository access and PDF, then submit both before the last session and retain confirmation.

## If a gate slips

Apply checklist section 9 in order. Cut SMS, fold Reporting into Booking with its own schema, use local-only FaaS, simplify moderation, reduce search, then limit schema comparison to the report. Preserve concurrency, replay, compensations, broker tracing, SLO measurements, RLS tests and decision justifications.
