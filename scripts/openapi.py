"""Export public gateway and internal Catalog contracts from the repository root."""
import json
from pathlib import Path

from gateway.main import app
from services.catalog.bootstrap.main import app as catalog
from services.booking.bootstrap.main import app as booking
from services.payment.bootstrap.main import app as payment
from services.notification.bootstrap.main import app as notification
from services.reporting.bootstrap.main import app as reporting

for name, api in (("gateway", app), ("catalog", catalog), ("booking", booking), ("payment", payment),
                  ("notification", notification), ("reporting", reporting)):
    Path(f"contracts/{name}.openapi.json").write_text(
        json.dumps(api.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
