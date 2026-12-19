# ADR-06 · Booking orchestrates payment and ticket delivery

Booking owns the order, inventory and ticket streams. Payment owns one simulated ledger row per tenant and order. A stateless function produces a PDF with a signed QR for each admission. Keeping coordination in Booking makes expiry, compensation and terminal order state inspectable by replay. Choreography would distribute these decisions across payment, generation and inventory consumers.

## State and transaction boundaries

The gateway derives the attendee from authentication. A lookup restricted by order and attendee resolves the tenant. The amount is calculated from the order stream. Only the local simulation accepts a payment mode. There is no card data or external money transfer.

```mermaid
sequenceDiagram
    participant A as Attendee
    participant G as Gateway
    participant B as Booking
    participant W as Saga worker
    participant P as Payment
    participant Q as RabbitMQ
    participant F as Ticket function
    A->>G: Hold seats then pay
    G->>B: Verified attendee and order
    B->>B: Lock hold, append PaymentPending with outbox
    B-->>A: 202 Accepted
    W->>P: Charge using order ID as idempotency key
    P-->>W: paid
    W->>W: Append PaymentSucceeded and set issuance deadline
    W->>Q: Confirmed PaymentSucceeded
    Q->>F: Deliver with trace context
    F->>F: Sign ticket IDs and save private PDFs
    F->>Q: Confirmed TicketsGenerated
    Q->>W: Deliver result
    W->>W: Append TicketIssued streams and TicketsIssued atomically
    A->>G: Poll order and download tickets
```

The worker claims outbox rows using row locks. PaymentPending and CompensationRequested are local commands. PaymentSucceeded travels through the durable eventhub.tickets topic exchange. The worker marks a row dispatched only after handling or broker confirmation. Other Booking events remain available for future consumers. The checkout worker polls every 300 ms when idle. The function confirms a result before acknowledging its trigger. The worker acknowledges a result after committing the database transaction.

The provider port supports charge and reverse. Payment serializes requests using the ledger primary key and row lock. A repeated request with the same order and amount returns the same outcome. Different parameters conflict. Reversing before charging records a void that prevents a delayed request from charging the customer. A real provider would also need external idempotency and reconciliation.

## Compensation

```mermaid
sequenceDiagram
    participant W as Booking saga
    participant P as Payment
    participant F as Ticket function
    alt Unpaid hold expires
        W->>W: Restore capacity and append HoldExpired
    else Decline, 5xx, timeout, or late charge
        W->>W: Append CompensationRequested
        W->>P: Reverse by order ID
        P-->>W: void or refunded
        W->>W: Restore seats once and append SeatsReleased
    else Storage error or issuance deadline
        F-->>W: GenerationFailed or no response
        W->>P: Reverse captured payment
        P-->>W: refunded
        W->>W: Restore seats and reject any late success
    end
```

The original ten-minute deadline applies through payment. Checkout excludes a hold from the ordinary expiry worker under the same database lock. The saga handles expired pending payments and allows two minutes after capture for generation. When a payment outcome is ambiguous, inventory remains reserved until reversal confirms. Failed reversal work stays pending. A broker or worker outage delays recovery. ADR 10 defines bounded backoff and circuit breaking. Operations dashboards expose the circuit state.

The invariant is eventual. Paid is transient. A settled success has one ticket per seat. A settled failure has no issued tickets and a void or refund. A failed or abandoned generation can leave private, inaccessible files. Add lifecycle cleanup before production.

## Why a function

Generation has a finite input, deterministic ticket keys and no process-local state. A payment triggers bounded work for up to 100 admissions. An on-demand function can scale with bursts without keeping a separate HTTP server alive. The local RabbitMQ runner emulates a trigger and remains running. Hosted FaaS deployment, cold-start measurements and cloud storage verification are pending.

The function derives each ticket ID from order ID and seat index. Redelivery writes the same object keys. A result must reference the current payment event and find an order still in Paid. Late or duplicate results do not issue a second set. The QR signs the version, tenant UUID and ticket UUID with HMAC-SHA256. The scanner uses the logged-in organizer's tenant. A valid signature alone cannot grant admission. The ticket stream must exist and accept a single TicketCheckedIn at the expected version.

## Message additions

All entries use schema v1. Booking events carry stream_id, position and data inside the versioned envelope. Generation results carry stream_id and cause, the original payment event UUID. Trace context travels in AMQP headers.

| Producer | Message | Data | Consumer |
|---|---|---|---|
| Booking | PaymentPending | mode | Saga worker |
| Booking | PaymentSucceeded | quantity | Ticket generator |
| Function | TicketsGenerated or GenerationFailed | stream_id, cause | Saga worker |
| Booking | CompensationRequested | reason, optional refund_minor | Saga worker |
| Booking | SeatsReleased | refunded, refund_minor, cancelled | Reporting and Notification |
| Booking | TicketsIssued | empty | Notification and Reporting |

The private storage adapter writes one PDF per admission to tenant UUID / ticket UUID.pdf. Local development mounts a named Docker volume read-only in Booking and writable in the generator. A preconfigured private S3-compatible bucket can replace the volume. Keep signing keys stable across restarts. Rotation needs a key identifier and a verification window for outstanding tickets.
