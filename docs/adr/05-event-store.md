# ADR-05 · Booking event store

## Decision

Booking owns one append-only PostgreSQL table for Order and Ticket streams. A stream is identified by a tenant UUID and stream UUID. The first event determines the aggregate type. The restricted booking_app login can select and insert events within the current tenant. It cannot edit or delete history. A dedicated migration job owns schema changes.

| Field | Meaning |
|---|---|
| tenant_id, stream_id, position | Unique stream position, starting at 1 |
| event_id | Unique occurrence ID shared with the outbox message |
| kind, schema_version | Decoder selected for this occurrence |
| payload | JSON facts needed for deterministic replay |
| occurred_at | UTC occurrence time, independent of ordering |

## Write and replay

The application loads records in position order, rejects gaps and invalid transitions, then validates the proposed changes against the caller's expected version. A new stream expects zero. The adapter checks the stored head and inserts consecutive positions. A primary key collision handles the race where two writers read the same head. The loser gets VersionConflict and must reload before deciding whether its command is still valid. A blind retry could duplicate a business operation.

Each batch uses a savepoint inside the tenant transaction. The event and outbox message share the same ID and occurrence timestamp. Failure of any insert rolls back the entire batch. Step 8 can use the outer transaction to include seat inventory. A future relay must handle duplicate deliveries. Publishing Booking events to the broker is still pending.

Full replay requires no snapshots or network calls. This keeps reconstruction simple for short histories but read cost grows with the stream. Measure replay costs before adding snapshots. A mutable order row would simplify current-state queries but require separate history and reconstruction logic. A dedicated event database would add infrastructure and complicate atomic writes with inventory.

## Event catalog

The producer is Booking. The common envelope carries event_id, tenant_id, event_type, version and occurred_at. Its payload contains stream_id, position and data. Future consumers include Reporting and Notification. These are domain facts. Public booking, payment authorization and QR verification must enforce their own preconditions before writing facts.

| Event | Schema | Data |
|---|---|---|
| OrderCreated | 1, historical | attendee_id, ticket_type_id, quantity, unit_price_mad in whole dirhams |
| OrderCreated | 2, current | attendee_id, ticket_type_id, quantity, unit_price_minor in centimes, currency MAD |
| OrderCancelled | 1 | reason |
| TicketIssued | 1 | order_id, ticket_type_id |
| TicketCheckedIn | 1 | check_in_id |

An old order for two seats at 85 MAD each replays as two seats at 8500 centimes each. The decoder transforms a copy in memory, preserving stored v1 data. Unknown versions fail explicitly. Stream position and schema version advance independently.

## Verification

Run `docker compose run --rm --build booking-replay` after local startup. The demo creates synthetic histories under a random tenant, reloads them and compares both reconstructed states. It rolls back before exit. The integration suite additionally verifies reconstruction after commit, a stale write, competing writers, isolation, rollback and preservation of v1 records.
