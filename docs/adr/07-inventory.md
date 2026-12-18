# ADR-07 · Inventory and expiring seat holds

## Decision

Booking owns available capacity. PostgreSQL stores a current counter per tenant and ticket type. Replaying all orders before each sale would make a popular ticket progressively more expensive to reserve. A Redis Lua script could atomically decrement a counter, but coordinating that change with PostgreSQL order history and the outbox would require separate recovery logic.

The gateway accepts attendee tokens and forwards only the authenticated subject and validated IDs and quantity. Booking fetches the current public event from Catalog, checks the start time and ticket type, and uses Catalog's tenant, capacity and integer price. Ticket definitions are immutable after approval. This synchronous check avoids relying on the readiness of the Catalog queue consumer. Catalog unavailability blocks new holds. Cancellation can race an in-flight lookup, so cancellation processing must reconcile outstanding orders in the refund work package.

## Transaction

1. Lazily insert inventory from the published ticket definition. A tenant-scoped primary key and ON CONFLICT DO NOTHING prevent replenishment on subsequent requests.
2. Decrement availability only when the matching row still has enough seats. PostgreSQL serializes conflicting updates on that row. A zero-row result becomes HTTP 409.
3. Store a hold with a database-generated deadline ten minutes ahead. Append OrderCreated and SeatsHeld to the order stream and enqueue both messages in the same transaction. Any failure rolls the counter back too.
4. Return the order ID, expiry time, quantity, total in minor units and currency. A hold is provisional. Retrying a successful POST creates a separate order. Do not automatically retry ambiguous responses.

## Expiry

A worker polls every five seconds. A fixed security-definer query exposes only tenant IDs with overdue holds. The restricted Booking role processes up to 100 rows per tenant per pass under RLS. Row locks with SKIP LOCKED let workers share the work. The worker restores capacity, records released_at and appends HoldExpired and its outbox row atomically. Repeated scans ignore released rows. Recovery after downtime happens at the next sweep. Under load, actual capacity release can lag the deadline.

SeatsHeld v1 contains the Catalog event ID and ISO expiry time. HoldExpired v1 has an empty data object. Both reuse the order stream identifier. Payment confirmation and the race between payment and expiry belong to the saga step. Until then every successful hold expires.

## Verification

The integration test sends 100 concurrent in-process HTTP requests to Booking with an immutable Catalog fixture and ten available seats. It verifies exact status counts, the database counter, event and outbox counts, and deadline bounds. It advances the test deadlines in disposable PostgreSQL, races two workers and replays each expired order. A separate test forces an outer transaction failure to verify inventory rollback.
