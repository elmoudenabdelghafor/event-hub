"""Local demo tenants. Executed inside the gateway with a password on stdin."""
import os
import sys
from datetime import datetime, timedelta, timezone
import httpx
from uuid import UUID

from gateway import provider, registry
from libs.platform_common.tenant import tenant_scope


# Local showcase. The title also selects a bundled category photograph in the UI.
SHOWCASE = [
    ("Atlas Sound Festival", "Music", "Marrakech", 350, 21, 19,
     "An open-air evening of electronic music and live percussion under the Marrakech sky."),
    ("Jazz by the Sea", "Music", "Casablanca", 180, 4, 20,
     "A waterfront set of jazz standards and original arrangements from Moroccan musicians."),
    ("Atlantic Surf Open", "Sports", "Taghazout", 0, 6, 9,
     "Watch local surfers compete on the Atlantic coast. Spectator admission is free."),
    ("Neon Nights", "Music", "Rabat", 250, 7, 21,
     "An evening of house, disco and immersive light installations in Rabat."),
    ("Taste of Morocco", "Food", "Marrakech", 120, 8, 17,
     "Meet local cooks and sample regional dishes at this evening food market."),
    ("The Comedy Club", "Comedy", "Casablanca", 150, 9, 20,
     "Catch a rotating lineup of stand-up comics performing in Darija and French."),
    ("Rabat City Run", "Sports", "Rabat", 90, 11, 8,
     "Join a community road race with a five-kilometre course for all levels."),
    ("Future Makers Summit", "Technology", "Tangier", 200, 13, 10,
     "A day of talks and workshops for developers, designers and founders."),
    ("Stories on Canvas", "Arts", "Fez", 60, 15, 16,
     "Explore an exhibition of paintings with a guided gallery walk."),
    ("Rhythms of Brass", "Music", "Tangier", 140, 18, 19,
     "A brass ensemble brings North African rhythms to an intimate live set."),
    ("Midnight Sessions", "Music", "Casablanca", 300, 24, 21,
     "A night of contemporary electronic music with guest DJs."),
    ("Golden Hour Live", "Music", "Agadir", 170, 27, 18,
     "Hear local bands play an outdoor show at sunset."),
    ("Sunday Social", "Music", "Rabat", 0, 32, 15,
     "Spend the afternoon with live performances and a community market."),
]


def showcase(tenant, index):
    headers = {"X-Tenant-Id": tenant, "X-Catalog-Key": os.environ["CATALOG_INTERNAL_KEY"]}
    with httpx.Client(base_url="http://catalog:8000", headers=headers, trust_env=False) as api:
        for title, category, city, price, days, hour, description in SHOWCASE[index::2]:
            found = api.get("/tenant/events", params={"q": title}).raise_for_status().json()["events"]
            if any(item["title"] == title for item in found):
                continue
            start = (datetime.now(timezone.utc) + timedelta(days=days)).replace(
                hour=hour, minute=0, second=0, microsecond=0)
            event = api.post("/tenant/events", json=dict(title=title, description=description,
                             starts_at=start.isoformat(), category=category, city=city)
                             ).raise_for_status().json()
            key = event["id"]
            api.post(f"/tenant/events/{key}/tickets", json=dict(
                name="General admission", price_minor=price * 100, capacity=200)).raise_for_status()
            api.post(f"/moderation/events/{key}/approve").raise_for_status()
            print("Published demo event", title)


def seed(password):
    if os.environ["AUTH_URL"] != "http://auth:9999":
        raise RuntimeError("Local Supabase required")
    for index, (tenant, name, email, policy, fee) in enumerate((
        ("10a50995-d9b9-493a-aa61-7e32f62292cc", "Rabat Live", "rabat@example.com", "full", 200),
        ("51c32f78-64db-4e62-bf4e-d3cf60ba1f85", "Casa Arts", "casa@example.com", "none", 350),
    )):
        key = UUID(tenant)
        with tenant_scope(key), registry.transaction() as db:
            if db.execute("SELECT 1 FROM tenants WHERE id=%s", (key,)).fetchone():
                print("Already seeded", name)
            else:
                config = registry.Settings(branding=name, refund_policy=policy, fee_bps=fee)
                registry.register(db, key, name, config)
                credentials = provider.Credentials(email=email, password=password)
                subject = provider.provision(credentials, "tenant_admin", key)
                registry.bind(db, subject, key, "tenant_admin")
                print("Created", name, email)
        showcase(tenant, index)


if __name__ == "__main__":
    seed(sys.stdin.read().strip())
