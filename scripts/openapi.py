"""Export public gateway and internal Catalog contracts from the repository root."""
import json
from pathlib import Path

from gateway.main import app
from services.catalog.bootstrap.main import app as catalog

for name, api in (("gateway", app), ("catalog", catalog)):
    Path(f"contracts/{name}.openapi.json").write_text(
        json.dumps(api.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
