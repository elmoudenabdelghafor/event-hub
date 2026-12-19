"""Build a local HTML print source. Run from the project root."""
from pathlib import Path
import json
import re
import markdown

docs = Path("docs")
source = (docs/"report.md").read_text(encoding="utf8")
source += "\n\n## Appendix A · Installation and API\n\n"
source += """Install Python 3.11, Git, Docker Compose v2 and Node for browser development. From the root run python -m pip install -r requirements-dev.txt, then python scripts/local.py up and python scripts/local.py seed. Open http://localhost:5173 and use the demo accounts listed in README. Run python scripts/demo.py with the stack running. The demo briefly stops the simulated payment provider. Stop with python scripts/local.py down. Keep the local .env private.

The gateway serves interactive API documentation at http://localhost:8000/docs. Authenticate through /api/auth/login and supply the access token as a Bearer credential. The public interface is listed below. The repository includes six OpenAPI documents in contracts with exact request and response types.

|Method|Path|Operation|
|---|---|---|
"""
for path, methods in json.loads(Path("contracts/gateway.openapi.json").read_text())["paths"].items():
    for method, item in methods.items():
        source += f"|{method.upper()}|{path}|{item['summary']}|\n"

for i, file in enumerate([docs/"catalog.md", docs/"operations.md", *sorted((docs/"adr").glob("*.md"))]):
    text = file.read_text(encoding="utf8")
    text = re.sub(r"^# ", "## ", text, flags=re.M)
    text = re.sub(r"^## ", "### ", text, flags=re.M)
    source += f"\n\n## Appendix {chr(66+i)} · {file.stem.replace('-', ' ').title()}\n\n" + text

content = markdown.markdown(source, extensions=["tables", "fenced_code", "sane_lists"])
content = content.replace('src="trace.png"', 'src="../docs/trace.png"')
style = """
@page{size:A4;margin:19mm 17mm 19mm}
body{font:10.2pt/1.4 'Segoe UI',sans-serif;color:#1b3143;margin:0}
h1,h2,h3,h4{break-after:avoid;line-height:1.18;color:#113955}
h1{font-size:35pt;margin-top:52mm;max-width:145mm}
h2{font-size:21pt;break-before:page;border-top:4px solid #168776;padding-top:6mm}
h3{font-size:14pt;margin-top:7mm;color:#126f67}
p,li{orphans:3;widows:3}
a{color:#146b75;text-decoration:none}
table{width:100%;border-collapse:collapse;font-size:9pt;line-height:1.32}
td,th{padding:4px 7px;text-align:left;overflow-wrap:anywhere;border-bottom:1px solid #b4cbd3}
th{background:#163d55;color:white} tr:nth-child(even){background:#f0f7f7} tr{break-inside:avoid}
code,pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:8.6pt}
pre{background:#f4f8fa;padding:9px;break-inside:avoid}
img,svg{max-width:100%;max-height:196mm;break-inside:avoid}
figure{text-align:center;margin:6mm 0;break-inside:avoid}
"""
Path(".venv/report.html").write_text('<!doctype html><meta charset=utf-8><title>EventHub</title><style>'
                                      +style+'</style>'+content, encoding="utf8")
