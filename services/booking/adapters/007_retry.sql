ALTER TABLE outbox ADD COLUMN attempts integer NOT NULL DEFAULT 0;
ALTER TABLE outbox ADD COLUMN retry_at timestamptz;
GRANT UPDATE(attempts,retry_at) ON outbox TO booking_app;
CREATE INDEX due_dispatch ON outbox(tenant_id,retry_at) WHERE published_at IS NULL;
