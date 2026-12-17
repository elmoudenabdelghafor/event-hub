from libs.platform_common.telemetry import create_api

app = create_api("catalog")


@app.get("/events")
async def events():
    return {"service": "catalog", "events": []}
