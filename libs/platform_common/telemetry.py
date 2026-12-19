import json
import time
import hashlib
import psycopg
from prometheus_client import CollectorRegistry, Histogram, Counter, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Response
import os

from fastapi import FastAPI, Request
from opentelemetry import propagate
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode


def make_tracer(service: str):
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        provider.add_span_processor(BatchSpanProcessor(
            OTLPSpanExporter(), schedule_delay_millis=500
        ))
    return provider


def create_api(service: str, *, lifespan=None) -> FastAPI:
    app = FastAPI(title=f"EventHub {service}", lifespan=lifespan)
    provider = make_tracer(service)
    app.state.provider = provider
    tracer = provider.get_tracer(service)
    app.state.tracer = tracer

    registry = CollectorRegistry()
    labels = ["service", "route", "method", "tenant", "status"]
    calls = Counter("eventhub_http_requests", "HTTP requests", labels, registry=registry)
    durations = Histogram("eventhub_http_duration_seconds", "HTTP latency", labels, registry=registry)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.get("/ready")
    def ready():
        if os.getenv("PGHOST"):
            try:
                with psycopg.connect(connect_timeout=2) as db:
                    db.execute("SELECT 1")
            except psycopg.Error:
                return Response(status_code=503)
        return {"service": service, "status": "ready"}

    @app.get("/health")
    async def health():
        return {"service": service, "status": "ok"}

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.monotonic()
        if request.url.path in ("/health", "/ready", "/metrics"):
            return await call_next(request)
        with tracer.start_as_current_span(
            request.method, context=propagate.extract(request.headers),
            kind=SpanKind.SERVER,
        ) as span:
            trace_id = format(span.get_span_context().trace_id, "032x")
            status = 500
            try:
                response = await call_next(request)
                status = response.status_code
                response.headers["X-Trace-Id"] = trace_id
                return response
            finally:
                route = getattr(request.scope.get("route"), "path", "unknown")
                scope = getattr(request.state, "tenant", None)
                if not scope and service != "gateway":
                    scope = request.headers.get("X-Tenant-Id")
                bucket = hashlib.sha256(str(scope).encode()).hexdigest()[0] if scope else "unscoped"
                method = request.method if request.method in ("GET", "POST", "PUT", "DELETE") else "OTHER"
                values = (service, route, method, bucket, status)
                calls.labels(*values).inc()
                durations.labels(*values).observe(time.monotonic() - started)
                span.update_name(f"{request.method} {route}")
                span.set_attribute("http.response.status_code", status)
                if status >= 500:
                    span.set_status(StatusCode.ERROR)
                print(json.dumps(dict(service=service, trace_id=trace_id,
                                      route=route, status=status)), flush=True)

    return app
