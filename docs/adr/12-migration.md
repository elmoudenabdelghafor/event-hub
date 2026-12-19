# ADR 12 · Incremental extraction

Use a Strangler Fig gateway to move a legacy ticketing installation one capability at a time. Maintain one authoritative writer per entity. Route by tenant cohort, observe error budgets, then expand the cohort. Avoid parallel charges or email sends during shadow comparisons.

1. Establish the gateway and identity mapping first. Preserve legacy buyer and tenant identifiers, validate membership and test denial across tenants before routing writes.
2. Extract public catalog search. Backfill events from a consistent snapshot, follow the change stream, compare listings, then move catalog writes. Discovery has no payment side effects.
3. Feed notification and reporting from the legacy outbox. Compare read-model hashes and counts. Keep external sends disabled until the original sender is drained.
4. Move Booking and inventory together at a sales pause per event. Drain open holds, import order history with original IDs, reconcile available seats and compare aggregate versions. Splitting seat allocation between two owners would risk overselling.
5. Cut over Payment behind PaymentPort with the existing order idempotency keys. Reconcile captured and refunded totals before enabling the ticket function. Keep the old QR verifier for unexpired legacy tickets.

Rollback read traffic at the gateway. After write ownership changes, fence the new writer, reconcile and copy the delta before moving traffic back. If reconciliation fails, pause sales and repair forward. Retire legacy tables after the refund window and retention review. This is a proposed migration from a hypothetical monolith. EventHub itself was developed service by service.
