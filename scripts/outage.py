"""Isolated local payment interruption with unconditional restoration."""
from pathlib import Path
import subprocess
import threading

ROOT = Path(__file__).resolve().parents[1]


def compose(*args):
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, timeout=90)


def main():
    opened = threading.Event()
    finished = threading.Event()
    result = []

    def exercise():
        with subprocess.Popen(["docker", "compose", "exec", "-T", "-e", "OUTAGE_DEMO=1",
                               "gateway", "python", "-u", "-"], cwd=ROOT,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            proc.stdin.write((ROOT / "scripts/checkout_smoke.py").read_bytes())
            proc.stdin.close()
            for line in proc.stdout:
                print(line.decode().strip(), flush=True)
                if b"OPEN PaymentPending" in line:
                    opened.set()
                    finished.set()
            result.append(proc.wait())
            finished.set()

    worker = threading.Thread(target=exercise, daemon=True)
    try:
        compose("stop", "payment")
        worker.start()
        finished.wait(75)
    finally:
        compose("start", "payment")
    worker.join(timeout=90)
    if not opened.is_set() or result != [0]:
        raise RuntimeError("Outage scenario failed")


if __name__ == "__main__":
    main()
