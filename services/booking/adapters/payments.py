import os
import httpx
from opentelemetry.propagate import inject

from libs.platform_common.tenant import tenant_id
from ..application.resilience import Unreachable
from ..application.checkout import AmbiguousPayment


class Payments:
    def request(self, order, operation):
        headers = {"X-Tenant-Id": str(tenant_id()), "Idempotency-Key": str(order.id),
                   "X-Payment-Key": os.environ["PAYMENT_INTERNAL_KEY"]}
        inject(headers)
        try:
            response = httpx.post(f"http://payment:8000/payments/{order.id}/{operation}",
                                  headers=headers, timeout=1 if operation == "charge" else 5,
                                  trust_env=False, json={"amount_minor": order.total_minor,
                                                         "mode": order.phase.mode,
                                                         "refund_minor": getattr(order.phase, "refund_minor", None)})
            response.raise_for_status()
            return response.json()["status"]
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise Unreachable from exc
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise AmbiguousPayment from exc
