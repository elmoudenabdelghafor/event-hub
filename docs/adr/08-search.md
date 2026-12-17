# ADR-08 · Catalog search and lifecycle

## Decision

Keep the searchable event document in the Catalog database. A stored tsvector covers title and description. A GIN index supports PostgreSQL websearch_to_tsquery with the simple configuration. City and category match case-insensitively. The day filter uses UTC. Pagination orders by start time and UUID. Search results respect the same row policies as event detail. Publication, suspension and cancellation change visibility at commit.

Elasticsearch could add language analyzers, typo tolerance and independent scaling. It would also require another deployment, index synchronization and a strategy for hiding suspended events during replication lag. Revisit this choice if measured latency or search quality demands it. The simple configuration offers no stemming or fuzzy matching.

## Boundaries

```mermaid
flowchart LR
    Client --> Gateway
    Gateway -->|HTTP, trace, internal key and verified scope| HTTP[Catalog HTTP adapter]
    HTTP --> Commands[Catalog use cases]
    Commands --> Rules[Event lifecycle and ticket rules]
    Commands --> Port[Repository port]
    Adapter[PostgreSQL adapter] -. implements .-> Port
    Adapter --> DB[(Events and outbox)]
    DB --> Relay[Outbox relay]
    Relay --> Rabbit[RabbitMQ]
    Rabbit --> Queue[booking.catalog]
```

Draft fields may change and ticket types may be added before approval. A ticket type belongs to a single event. Store it in the event document and lock the row for changes. Booking will own mutable seat availability. The platform approves a draft with at least one ticket type, can suspend it, and can approve it again. Only drafts can be hard-deleted. Removal cancels an event and retains its history. Cancellation is terminal. An administrator selects a tenant explicitly for moderation. Ordinary organizer requests always use the signed tenant.

The gateway handles user blocking because it owns the identity registry. Blocked users lose authenticated API access on the next request, including with existing tokens. Public browsing remains available. The local provider can still issue credentials. The internal Catalog key protects scoped routes on the Compose network. Use transport security and workload identity before exposing service traffic outside the local environment.

## Messages

The API writes event data and outbox rows inside one transaction. A separate relay has access only to the outbox. It sends persistent JSON with publisher confirmation to the durable topic exchange `eventhub.catalog`, routing by type. The durable `booking.catalog` queue binds all keys for the upcoming Booking consumer. Additional consumers need separate queues. A relay crash after confirmation may duplicate a delivery. Deduplicate by envelope event_id, distinct from the Catalog entity ID in payload.event_id.

| Routing key | Version | Trigger | Payload fields |
|---|---|---|---|
| TicketTypeDefined | 1 | First approval, once per ticket type | event_id, ticket |
| EventPublished | 1 | Approval or restoration | event_id, event |
| EventSuspended | 1 | Platform suspension | event_id |
| EventCancelled | 1 | Organizer cancellation or moderator removal | event_id, reason |

Example of a cancellation message from Catalog for the future Booking consumer. Trace context travels via AMQP headers.

```json
{
  "event_id": "95db95c9-89d5-41a4-a0b8-2d72e3af253f",
  "tenant_id": "10a50995-d9b9-493a-aa61-7e32f62292cc",
  "event_type": "EventCancelled",
  "version": 1,
  "occurred_at": "2026-12-17T20:00:00Z",
  "payload": {"event_id": "46a00ec9-847f-4d50-8776-73187ff6f924", "reason": "cancel"}
}
```
