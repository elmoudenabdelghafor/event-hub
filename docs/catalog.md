# Message catalog

All domain messages carry event_id, tenant_id, occurred_at, event_type, version and payload. The message UUID is stable across retries. Trace headers travel separately. Booking outbox payloads contain stream_id, position and data. The examples below show the inner data, using short identifiers for readability. The [operations example](operations.md) includes a complete envelope.

| Name | Version | Producer to consumer | Data example |
|---|---|---|---|
| TicketTypeDefined | 1 | Catalog to Booking relay | event_id E, ticket with id T and capacity 80 |
| EventPublished | 1 | Catalog via Booking to Reporting | event_id E, event with tickets and start time |
| EventSuspended | 1 | Catalog to Booking relay | event_id E |
| EventCancelled | 1 | Catalog to Booking and Reporting | event_id E, reason cancel |
| OrderCreated | 1, 2 | Booking to order replay | attendee_id B, ticket_type_id T, quantity 1, unit_price_minor 500, currency MAD. Version 1 uses unit_price_mad 5 |
| SeatsHeld | 1 | Booking to Reporting | event_id E, expires_at UTC timestamp |
| HoldExpired | 1 | Booking to Reporting | empty |
| OrderCancelled | 1 | Booking to Reporting and Notification | reason Event cancelled |
| PaymentPending | 1 | Booking to dispatcher | mode success |
| PaymentSucceeded | 1 | Booking to ticket generator | quantity 2 |
| CompensationRequested | 1 | Booking to dispatcher | reason Event cancelled, refund_minor 1000 |
| TicketsGenerated | 1 | Function to Booking | stream_id O, cause payment message ID |
| GenerationFailed | 1 | Function to Booking | stream_id O, cause payment message ID |
| TicketIssued | 1 | Booking to ticket replay | order_id O, ticket_type_id T |
| TicketsIssued | 1 | Booking to Reporting and Notification | empty |
| TicketCheckedIn | 1 | Booking to Reporting | check_in_id C |
| SeatsReleased | 1 | Booking to Reporting and Notification | refunded true, refund_minor 1000, cancelled true |

Suspension and ticket definition are acknowledged without inventory changes. Booking validates current offers through Catalog at reservation time. The outbox also holds replay-only events. Retention and compaction require an operational policy.

```mermaid
flowchart LR
    Catalog -->|catalog outbox| Relay
    Relay -->|publication and cancellation| Booking
    Booking -->|HTTP by order ID| Payment
    Booking -->|PaymentSucceeded| RabbitMQ
    RabbitMQ --> Function
    Function -->|generation result| Booking
    Booking -->|confirmed operation facts| Reporting
    Booking -->|issuance and release| Notification
    Notification -->|exhausted retries| DLQ
```

## Service data model

| Owner | Main keys and relationships | Consistency boundary |
|---|---|---|
| Registry | tenants.id to memberships.tenant_id, blocked_users.subject | Tenant and membership checks within a scoped transaction |
| Catalog | Tenant and event ID own a document containing ticket types and publication state | Document and outbox commit together |
| Booking | tenant, stream and position identify a fact. Inventory keys ticket type. Holds join orders to inventory. Cancelled events fence allocation | Seat changes, events and outbox share a transaction |
| Payment | tenant and order identify a single amount, mode, status and refund amount | Row lock serializes charge and reverse |
| Notification | tenant, order, kind and channel identify delivery. Buyer selects inbox entries | Persist scheduled work before acknowledging input |
| Reporting | Unique journal message ID. Tenant and catalog event key sales and checkpoint rows | Journal insert, projection and checkpoint commit together |
| Ticket function | Object key derived from tenant and ticket | Repeated writes target the same artifact |
