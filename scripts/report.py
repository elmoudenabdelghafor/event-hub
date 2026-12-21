"""Compile the editable LaTeX report and package an Overleaf-ready source archive."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SOURCE = DOCS / "latex"
IMAGE = "eventhub-report-tex"


def build():
    flags = ["-pdf", "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", "main.tex"]
    with tempfile.TemporaryDirectory(prefix=".report-", dir=DOCS) as folder:
        work = Path(folder)
        shutil.copytree(SOURCE, work, dirs_exist_ok=True)
        if shutil.which("latexmk"):
            command = ["latexmk", *flags]
        else:
            if subprocess.run(["docker", "image", "inspect", IMAGE],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                subprocess.run(["docker", "build", "-t", IMAGE, "-"],
                               input=(ROOT / "scripts/report.Dockerfile").read_bytes(), check=True)
            command = ["docker", "run", "--rm", "--network=none",
                       "-v", f"{work}:/report", "-w", "/report", IMAGE, "latexmk", *flags]
        subprocess.run(command, cwd=work, check=True)
        log = (work / "main.log").read_text(encoding="utf8", errors="replace")
        if "There were undefined references" in log or "multiply defined" in log:
            raise RuntimeError("Resolve LaTeX references before packaging")
        with zipfile.ZipFile(work / "sources.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(SOURCE.rglob("*")):
                if path.is_file() and (path.suffix == ".tex" or path.parent.name in
                                       {"Screenshots", "Diagrams", "Logos"}):
                    bundle.write(path, path.relative_to(SOURCE))
        (work / "main.pdf").replace(DOCS / "EventHub.pdf")
        (work / "sources.zip").replace(DOCS / "EventHub-LaTeX.zip")


if __name__ == "__main__":
    build()
