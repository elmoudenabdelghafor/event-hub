import json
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

    @app.get("/health")
    async def health():
        return {"service": service, "status": "ok"}

    @app.middleware("http")
    async def observe(request: Request, call_next):
        if request.url.path == "/health":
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
                span.update_name(f"{request.method} {route}")
                span.set_attribute("http.response.status_code", status)
                if status >= 500:
                    span.set_status(StatusCode.ERROR)
                print(json.dumps(dict(service=service, trace_id=trace_id,
                                      route=route, status=status)), flush=True)

    return app
