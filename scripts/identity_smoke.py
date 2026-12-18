"""Run inside the local gateway only. Create and remove unique test accounts."""
import os
import secrets
import time
from uuid import UUID, uuid4
from libs.platform_common.tenant import tenant_scope

import httpx
import jwt

from gateway import provider, registry


def run():
    if os.environ["AUTH_URL"] != "http://auth:9999":
        raise RuntimeError("Requires the local Supabase container")
    prefix = uuid4().hex
    created = []
    tenants = {}
    forged = str(uuid4())

    def account(role):
        return {"email": f"{prefix}-{role}@example.com", "password": secrets.token_hex(20)}

    with httpx.Client(base_url="http://localhost:8000/api/", timeout=10, trust_env=False) as api:
        def call(method, path, token=None, data=None, expected=200):
            headers = {"X-Tenant-Id": forged}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            response = api.request(method, path, headers=headers, json=data)
            if response.status_code != expected:
                raise RuntimeError(f"{method} {path}: expected {expected}, got {response.status_code}")
            return response.json()

        def login(account, role):
            token = call("POST", "auth/login", data=account)["access_token"]
            if call("GET", "me", token)["role"] != role:
                raise RuntimeError("Unexpected role")
            return token

        try:
            root = account("root")
            created.append(provider.provision(provider.Credentials(**root), "platform_admin"))
            platform = login(root, "platform_admin")
            admin = account("admin")
            body = {"name": prefix, "admin": admin, "config": {"branding": "Test"}}
            result = call("POST", "tenants", platform, body, 201)
            tenant = result["tenant_id"]
            tenants[tenant] = prefix
            created.append(result["admin_id"])
            call("POST", "tenants", platform, body, 409)
            manager = login(admin, "tenant_admin")
            second = account("other")
            other = call("POST", "tenants", platform, {
                "name": prefix + "-B", "admin": second, "config": {"branding": "B"}
            }, 201)
            forged = other["tenant_id"]
            tenants[forged] = prefix + "-B"
            created.append(other["admin_id"])
            manager_b = login(second, "tenant_admin")
            before = call("GET", "tenant", manager_b)
            if before["tenant_id"] != forged:
                raise RuntimeError("Wrong tenant for B")
            if call("GET", f"tenant?tenant_id={forged}", manager)["tenant_id"] != tenant:
                raise RuntimeError("Tenant A read tenant B")
            call("PUT", "tenant/config", manager,
                 {"branding": "Denied", "tenant_id": forged}, 422)
            call("PUT", "tenant/config", manager, {"branding": "Updated", "fee_bps": 50})
            if call("GET", "tenant", manager_b) != before:
                raise RuntimeError("Tenant A modified tenant B")
            print("Verified API isolation against forged tenant headers, query and body")
            staff = account("staff")
            created.append(call("POST", "tenant/staff", manager, staff, 201)["subject"])
            worker = login(staff, "organizer_staff")
            if call("GET", "tenant", worker)["config"]["fee_bps"] != 50:
                raise RuntimeError("Settings were not persisted")
            call("PUT", "tenant/config", worker, {"branding": "Denied"}, 403)
            call("PUT", "tenant/config", manager,
                 {"branding": "Denied", "tenant_id": str(uuid4())}, 422)
            if call("GET", "tenant/events", worker)["tenant_id"] != tenant:
                raise RuntimeError("Wrong tenant in Catalog")
            details = {"title": "Test", "starts_at": "2030-05-04T20:00:00Z",
                       "category": "Music", "city": "Rabat"}
            draft = call("POST", "tenant/events", worker, details, 201)
            key = draft["id"]
            path = f"tenant/events/{key}"
            moderation = f"moderation/tenants/{tenant}/events"
            try:
                call("GET", f"events/{key}", expected=404)
                call("GET", path, manager_b, expected=404)
                call("DELETE", path, manager_b, expected=404)
                call("POST", f"{moderation}/{key}/approve", manager, expected=403)
                call("PUT", path, manager, details | {"title": "Updated"})
                call("POST", path + "/tickets", manager,
                     {"name": "Free", "price_minor": 0, "capacity": 10}, 201)
                if call("GET", moderation, platform)["events"][0]["title"] != "Updated":
                    raise RuntimeError("Unexpected moderation view")
            finally:
                call("DELETE", path, manager)
            print("Verified draft CRUD, ticket types and platform review permissions")
            visitor = account("visitor")
            created.append(call("POST", "auth/register", data=visitor, expected=201)["subject"])
            attendee = login(visitor, "attendee")
            missing = {"event_id": key, "ticket_type_id": str(uuid4()), "quantity": 1}
            call("POST", "holds", manager, missing, 403)
            call("POST", "holds", attendee, missing, 404)
            print("Verified gateway to Booking to Catalog for unavailable events")
            block = f"moderation/users/{created[-1]}/block"
            call("PUT", block + "?blocked=true", platform)
            try:
                call("GET", "me", attendee, expected=403)
            finally:
                call("PUT", block + "?blocked=false", platform)
            call("GET", "me", attendee)
            call("POST", "tenants", attendee, body, 403)
            call("GET", "tenant", attendee, expected=403)
            call("GET", "tenant", expected=401)
            print("Verified all four roles, onboarding, config, and Catalog tenant propagation")
        finally:
            for tenant, name in tenants.items():
                with tenant_scope(UUID(tenant)), registry.transaction() as db:
                    db.execute("DELETE FROM memberships WHERE tenant_id=%s", (tenant,))
                    db.execute("DELETE FROM tenants WHERE id=%s AND name=%s", (tenant, name))
            token = jwt.encode({"role": "service_role", "exp": int(time.time()) + 60},
                               provider.secret(), algorithm="HS256")
            for subject in created:
                httpx.delete(f"http://auth:9999/admin/users/{subject}",
                             headers={"Authorization": f"Bearer {token}"}).raise_for_status()


if __name__ == "__main__":
    run()
