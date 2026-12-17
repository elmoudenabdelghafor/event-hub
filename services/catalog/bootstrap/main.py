from libs.platform_common.telemetry import create_api
from libs.platform_common.tenant import tenant_scope, tenant_id
from fastapi import Header
from uuid import UUID

app = create_api("catalog")


@app.get("/events")
async def events(x_tenant_id: UUID | None = Header(None)):
    if x_tenant_id:
        with tenant_scope(x_tenant_id):
            return {"service": "catalog", "events": [], "tenant_id": tenant_id()}
    return {"service": "catalog", "events": []}
