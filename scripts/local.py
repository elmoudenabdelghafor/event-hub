"""Local Compose lifecycle and Jaeger smoke test."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def configure():
    path = ROOT / ".env"
    if path.exists():
        keys = {line.partition("=")[0].strip() for line in path.read_text().splitlines()}
        missing = [k for k in ("AUTH_JWT_SECRET", "AUTH_DB_PASSWORD", "REGISTRY_DB_PASSWORD",
                               "REGISTRY_APP_PASSWORD", "DEMO_ADMIN_PASSWORD",
                               "CATALOG_APP_PASSWORD", "CATALOG_RELAY_PASSWORD",
                               "CATALOG_INTERNAL_KEY", "BOOKING_APP_PASSWORD", "BOOKING_INTERNAL_KEY",
                               "OPS_INTERNAL_KEY", "REPORTING_APP_PASSWORD", "NOTIFICATION_APP_PASSWORD",
                               "PAYMENT_APP_PASSWORD", "PAYMENT_INTERNAL_KEY",
                               "TICKET_SIGNING_KEY", "TICKET_STORAGE_SECRET")
                   if k not in keys]
        if missing:
            with path.open("a", encoding="utf-8") as stream:
                for key in missing:
                    print(f"\n{key}={secrets.token_hex(32)}", file=stream)
    if not path.exists():
        template = (ROOT / ".env.example").read_text(encoding="utf-8")
        with path.open("x", encoding="utf-8") as stream:
            for line in template.splitlines():
                if line.endswith("=") and not line.startswith("#"):
                    line += secrets.token_hex(32)
                print(line, file=stream)


def compose(*args):
    return subprocess.check_output(
        ["docker", "compose", *args], cwd=ROOT, text=True
    ).strip()


def smoke():
    jaeger = compose("port", "jaeger", "16686")
    address = compose("port", "gateway", "8000")
    with urlopen(f"http://{address}/api/events", timeout=6) as response:
        trace_id = response.headers["X-Trace-Id"]
        body = json.load(response)
        if not trace_id or body.get("service") != "catalog" or not isinstance(body.get("events"), list):
            raise RuntimeError("Unexpected gateway response")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with urlopen(f"http://{jaeger}/api/traces/{trace_id}", timeout=3) as r:
                for trace in json.load(r)["data"] or []:
                    names = {p["serviceName"] for p in trace["processes"].values()}
                    if {"gateway", "catalog"} <= names:
                        for service in ("gateway", "catalog"):
                            if trace_id not in compose("logs", "--tail", "100", service):
                                raise RuntimeError(f"Missing trace in {service} logs")
                        print(f"Verified http://{jaeger}/trace/{trace_id}")
                        return
        except URLError:
            pass
        time.sleep(2)
    raise RuntimeError(f"Missing gateway and Catalog spans in Jaeger for {trace_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["up", "down", "smoke", "config", "identity", "seed",
                                           "checkout", "replay"])
    action = parser.parse_args().action
    if action in ("up", "config"):
        configure()
        compose("config", "--quiet")
    if action == "up":
        subprocess.run(["docker", "compose", "up", "--build", "-d", "--wait",
                        "--wait-timeout", "180"], cwd=ROOT, check=True)
    if action == "replay":
        print(compose("run", "--rm", "--no-deps", "reporting-migrate", "replay"))
    if action == "down":
        compose("down")
    if action in ("smoke", "up"):
        smoke()
    if action in ("identity", "checkout"):
        subprocess.run(["docker", "compose", "exec", "-T", "-e",
                        "JAEGER_ADDRESS=" + compose("port", "jaeger", "16686"),
                        "gateway", "python", "-"],
                       input=(ROOT / f"scripts/{action}_smoke.py").read_bytes(),
                       cwd=ROOT, check=True)
    if action == "seed":
        configure()
        password = next(line.partition("=")[2] for line in (ROOT / ".env").read_text().splitlines()
                        if line.startswith("DEMO_ADMIN_PASSWORD="))
        subprocess.run(["docker", "compose", "exec", "-T", "gateway", "python", "-c",
                        (ROOT / "scripts/seed.py").read_text()],
                       input=password.encode(), cwd=ROOT, check=True)
