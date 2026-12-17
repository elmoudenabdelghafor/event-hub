CREATE TABLE blocked_users (subject uuid PRIMARY KEY, blocked_at timestamptz DEFAULT now());
GRANT SELECT, INSERT, DELETE ON blocked_users TO eventhub_registry;
