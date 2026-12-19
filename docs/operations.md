# EventHub operations

## Cancellation sequence

```mermaid
sequenceDiagram
    actor Buyer
    actor Organizer
    participant Gateway
    participant Catalog
    participant Booking
    participant Payment
    participant RabbitMQ
    participant Notification
    participant Reporting
    alt Attendee cancels an order
        Buyer->>Gateway: POST /api/orders/{id}/cancel?expected=partial
        Gateway->>Booking: Resolve order ownership and tenant
        Gateway->>Gateway: Read current tenant settings and check expected policy
        Gateway->>Booking: Cancel with trusted policy
    else Organizer cancels an event
        Organizer->>Gateway: Cancel event
        Gateway->>Catalog: Authorize and mark cancelled
        Catalog->>RabbitMQ: EventCancelled via outbox
        RabbitMQ->>Booking: Mark event closed and lock active orders
    end
    loop Each affected order
        alt Unpaid hold
            Booking->>Booking: Release capacity and append OrderCancelled
        else Paid or in flight
            Booking->>Booking: Append CompensationRequested and block admission
            Booking->>Payment: Reverse by order ID and requested amount
            Payment-->>Booking: Refunded or void
            Booking->>Booking: Append SeatsReleased and restore inventory once
        end
        Booking->>RabbitMQ: Confirm persistent operation fact
        RabbitMQ->>Notification: Suppress pending reminders and schedule cancellation
        RabbitMQ->>Reporting: Update event totals and checkpoint
    end
```

The gateway derives the tenant from the authenticated buyer's order. The optional expected policy protects the confirmation dialog against stale terms. A mismatch returns HTTP 409. Full returns the order total, partial returns half rounded up to the nearest centime and none returns zero. The selected amount persists in the order stream before Payment is contacted. Attendees can cancel unused issued tickets before the event starts. Check-in takes the parent hold lock and rejects a closed order. Previously downloaded QR images remain on the device but no longer admit the holder.

An exclusive event lock serializes organizer cancellation against new reservations. A tenant-scoped marker prevents new holds and duplicate batches. The process manager releases holds and requests full reversals for active payments. Orders already reversing keep their recorded amount. Acknowledgment follows commit. The order ID identifies each payment attempt and its reversal.

## Broker contracts

The durable topic exchange `eventhub.operations` uses the event type as its routing key. Catalog publication and cancellation retain their original envelopes. Booking facts retain the original event UUID, tenant UUID, timestamp and version. The payload carries stream_id, position and data along with event_id, ticket_type, capacity, order_id, buyer, quantity, amount, issued and info. The envelope event_id identifies a message. The payload event_id identifies a catalog event. Money uses integer MAD centimes.

Example of a version 1 release after a partial refund

```json
{
  "event_id": "00000000-0000-4000-8000-000000000001",
  "tenant_id": "00000000-0000-4000-8000-000000000002",
  "occurred_at": "2026-12-19T12:00:00Z",
  "event_type": "SeatsReleased",
  "version": 1,
  "payload": {
    "stream_id": "00000000-0000-4000-8000-000000000003",
    "order_id": "00000000-0000-4000-8000-000000000003",
    "event_id": "00000000-0000-4000-8000-000000000004",
    "ticket_type": "00000000-0000-4000-8000-000000000005",
    "buyer": "00000000-0000-4000-8000-000000000006",
    "position": 7, "capacity": 80, "quantity": 1, "amount": 501, "issued": true,
    "info": {"title": "Rabat Live", "starts_at": "2027-01-16T20:00:00Z"},
    "data": {"cancelled": true, "refunded": true, "refund_minor": 251}
  }
}
```

## Delivery

The notification.events queue receives TicketsIssued, OrderCancelled and SeatsReleased. Only explicit cancellations trigger cancellation messages. Each delivery is unique by tenant, order, message kind and channel. A cancellation suppresses outstanding reminders and prevents late confirmation events from scheduling more. Delivery checks the tenant's enabled channels. Resend receives a stable delivery ID as the idempotency key. Only the email adapter requests an address from the gateway when live delivery is configured.

A failed attempt waits 2, 4 and then 8 seconds. The fourth failure publishes the delivery UUID and error class to notification.dead and retains a dead row in deliveries. Dead-letter publication can repeat if the database commit fails after RabbitMQ confirms. Operators can correlate copies by UUID. The attendee inbox exposes only the authenticated user's delivered or simulated messages.

## Reporting

The reporting.events queue receives publication, cancellation, hold, expiry, issuance, release and check-in facts. Reporting strips buyer and order display information before journaling. One transaction inserts a unique message, folds the latest position of each order, counts distinct scans and updates sales and checkpoints. Row policies restrict reads by tenant. The organizer dashboard sums event rows to obtain tenant totals. Scans remain historical when tickets are refunded.

Run `make replay` or `python scripts/local.py replay` with the stack running. The owner job locks the journal, hashes the ordered sales and checkpoints, drops only those two derived tables, rebuilds and compares both hashes inside one transaction. A mismatch rolls back the transaction. Replay never contacts Payment or Notification.
