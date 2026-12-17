# ADR-09 · Identity, tenant ownership and cloud services

17 December 2026 · Accepted for local development. Hosted deployment remains pending.

## Identity and tenancy

Use Supabase Auth for password handling and token issuance. The local Compose environment runs its GoTrue server and dedicated PostgreSQL database. This gives a reproducible demo without external accounts or email delivery. Supabase Auth is the proposed hosted identity BaaS. Local development uses a shared signing key to simplify bootstrap. A compromised gateway could issue arbitrary tokens. Before hosted use, switch to the project's asymmetric verification keys and separate the provisioning credential from token verification.

The gateway owns the identity registry in its own PostgreSQL database. Keep one organizer membership per subject for the first release. Attendees and platform administrators have platform-wide identities. Onboarding creates a new administrator account. Existing email addresses cannot be assigned a second role. A future membership switcher would require token reissuance and an explicit authorization check.

Read role and tenant from signed app_metadata and require a matching membership for organizer operations. Ignore user_metadata, request tenant headers and body identifiers. See [Supabase JWTs](https://supabase.com/docs/guides/auth/jwts) and [Supabase metadata guidance](https://supabase.com/docs/guides/database/postgres/row-level-security#authjwt). Public catalog browsing carries no tenant. Catalog trusts the internal network boundary for now. Network isolation and service authentication need review before deployment.

Registry writes share a transaction. A provider failure rolls back the registry insert. If the provider creates a user but the registry commit fails, the account has no matching membership and cannot access tenant data. Operators must reconcile such accounts before retrying. The local database logins are bootstrap owners. Step 5 covers restricted logins and row-level security.

## Remaining service choices

- Supabase Storage for private ticket PDFs and QR codes. Short-lived signed downloads avoid a custom file server. The trade-off is dependence on provider access policies.
- Resend for transactional email. Its HTTP API fits a notification adapter. Delivery still requires sender verification and asynchronous failure handling.
- AWS Lambda with a Python handler for ticket generation. Bursty issuance benefits from per-invocation scaling. Package size, cold starts and duplicate deliveries require measurement and idempotent processing. Use the same handler from a local RabbitMQ runner.

Storage, email and function choices guide later work packages. None are provisioned by Step 4.
