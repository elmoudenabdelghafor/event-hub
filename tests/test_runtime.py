import io
import json
import socket
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import uvicorn
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from gateway import main as gateway
from services.catalog.bootstrap.main import app as catalog


class RuntimeTests(unittest.TestCase):
    @patch("services.catalog.bootstrap.main.repository")
    def test_gateway_catalog_trace(self, repo):
        repo.return_value.__enter__.return_value.search.return_value = []
        exporter = InMemorySpanExporter()
        for api in (gateway.app, catalog):
            api.state.provider.add_span_processor(SimpleSpanProcessor(exporter))

        with socket.socket() as sock, TestClient(gateway.app) as client:
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}"
            server = uvicorn.Server(uvicorn.Config(catalog, log_level="warning"))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 5
                while not server.started and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(server.started)
                with patch.object(gateway, "CATALOG_URL", url), redirect_stdout(io.StringIO()) as logs:
                    response = client.get("/api/events")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"service": "catalog", "events": []})
                trace_id = response.headers["X-Trace-Id"]
                records = [json.loads(line) for line in logs.getvalue().splitlines()]
                self.assertEqual({r["service"] for r in records}, {"gateway", "catalog"})
                self.assertEqual({r["trace_id"] for r in records}, {trace_id})
                spans = {s.name: s for s in exporter.get_finished_spans()}
                self.assertEqual({format(s.context.trace_id, "032x") for s in spans.values()},
                                 {trace_id})
                outbound = spans["GET catalog /events"]
                self.assertEqual(outbound.parent.span_id, spans["GET /api/events"].context.span_id)
                self.assertEqual(spans["GET /events"].parent.span_id, outbound.context.span_id)
            finally:
                server.should_exit = True
                thread.join(timeout=5)

    def test_health(self):
        for api, name in ((gateway.app, "gateway"), (catalog, "catalog")):
            with TestClient(api) as client:
                self.assertEqual(client.get("/health").json(), {"service": name, "status": "ok"})
