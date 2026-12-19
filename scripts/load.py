"""Stream short-lived synthetic accounts into k6 without writing tokens to disk."""
from contextlib import ExitStack
import json
import math
from pathlib import Path
import subprocess
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]


def release(proc):
    proc.communicate(input="done\n", timeout=45)
    if proc.returncode:
        raise RuntimeError("Fixture cleanup failed")


def run():
    network = subprocess.check_output(["docker", "inspect", "--format",
        "{{range .NetworkSettings.Networks}}{{.NetworkID}}{{end}}",
        subprocess.check_output(["docker", "compose", "ps", "-q", "gateway"], text=True).strip()],
        text=True).strip()
    results = {}
    with ExitStack() as stack:
        fixture = {}
        for name in "AB":
            proc = subprocess.Popen(["docker", "compose", "exec", "-T", "-e", "LOAD_FIXTURE=1",
                                     "gateway", "python", "-u", "-c",
                                     (ROOT / "scripts/checkout_smoke.py").read_text()],
                                    text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            stack.callback(release, proc)
            fixture[name] = json.loads(proc.stdout.readline())
        for phase in ("baseline", "flash"):
            source = "const fixture=" + json.dumps(fixture) + ";const flash=" + json.dumps(
                phase == "flash") + ";\n" + (ROOT / "scripts/journeys.js").read_text()
            output = subprocess.check_output(["docker", "run", "--rm", "-i", "--network", network,
                "grafana/k6:1.0.0", "run", "--quiet", "--no-summary", "--out", "json=-", "-"],
                text=True, input=source)
            groups = defaultdict(list)
            for line in output.splitlines():
                if not line.startswith("{"):
                    continue
                item = json.loads(line)
                if item.get("type") == "Point" and "tenant" in item["data"]["tags"]:
                    groups[item["data"]["tags"]["tenant"], item["metric"]].append(item["data"]["value"])
            for tenant in "AB":
                row = {}
                for key in ["booking_ok", "booking_ms", "payment_ok", "payment_ms"]:
                    values = sorted(groups[tenant, key])
                    if not values:
                        raise RuntimeError("No samples for " + key)
                    row[key] = (round(100*sum(values)/len(values), 2) if key.endswith("ok")
                                else values[math.ceil(len(values)*.95)-1])
                    row[key+"_n"] = len(values)
                if row["booking_ok_n"] != (30 if phase == "flash" and tenant == "A" else 10):
                    raise RuntimeError("Incomplete load phase")
                results[phase+" "+tenant] = row
                print(phase, tenant, row, flush=True)
    (ROOT / "docs/load-results.json").write_text(json.dumps(results, indent=2)+"\n")


if __name__ == "__main__":
    run()
