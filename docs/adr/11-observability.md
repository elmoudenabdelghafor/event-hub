# ADR 11 · Measurement contract

Measure each tenant and phase separately. The baseline is ten single-seat journeys per tenant with one virtual user each. The flash phase has thirty journeys on A with six virtual users and ten on B with one. Each window spans that phase's completed iterations. Capacity exceeds demand. Use valid synthetic accounts and successful payment mode. Include timeouts as failures and latency samples. Exclude explicit user declines from payment success. Never exclude technical errors.

| Indicator | Target | Boundary |
|---|---:|---|
| Booking success | >= 99% | HTTP 201 holds divided by attempted holds |
| Booking p95 | <= 1500 ms | Gateway hold request including transport |
| Payment success | >= 99% | Orders reaching TicketsIssued divided by eligible payment attempts |
| Payment p95 | <= 10000 ms | Pay submission through first observed issuance or failure, including polling |

Use the nearest-rank percentile on raw k6 samples. These short windows test local operation. Ten requests have coarse success resolution and cannot establish monthly reliability. Prometheus uses five-minute rolling HTTP rates and histogram estimates for diagnosis. Acceptance uses the client observations because HTTP 202 alone says nothing about eventual issuance.

Record service, route template, method, status and sixteen tenant buckets plus unscoped traffic. Hash buckets limit time-series growth and can collide. Separate synthetic tenant labels in the load driver distinguish the two cohorts. Trace IDs belong in logs only. Readiness probes the service database. Health checks process liveness.
