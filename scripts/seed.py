"""Local demo tenants. Executed inside the gateway with a password on stdin."""
import os
import sys
from uuid import UUID

from gateway import provider, registry
from libs.platform_common.tenant import tenant_scope


def seed(password):
    if os.environ["AUTH_URL"] != "http://auth:9999":
        raise RuntimeError("Local Supabase required")
    for tenant, name, email, policy, fee in (
        ("10a50995-d9b9-493a-aa61-7e32f62292cc", "Rabat Live", "rabat@example.com", "full", 200),
        ("51c32f78-64db-4e62-bf4e-d3cf60ba1f85", "Casa Arts", "casa@example.com", "none", 350),
    ):
        key = UUID(tenant)
        with tenant_scope(key), registry.transaction() as db:
            if db.execute("SELECT 1 FROM tenants WHERE id=%s", (key,)).fetchone():
                print("Already seeded", name)
                continue
            config = registry.Settings(branding=name, refund_policy=policy, fee_bps=fee)
            registry.register(db, key, name, config)
            credentials = provider.Credentials(email=email, password=password)
            subject = provider.provision(credentials, "tenant_admin", key)
            registry.bind(db, subject, key, "tenant_admin")
            print("Created", name, email)


if __name__ == "__main__":
    seed(sys.stdin.read().strip())
