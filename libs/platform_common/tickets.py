"""Ticket artifact keys and signing shared by issuer and verifier."""
import hmac
import os
from pathlib import Path
from uuid import UUID, uuid5


def ticket_keys(order: UUID, quantity: int):
    return [uuid5(order, f"ticket:{i}") for i in range(quantity)]


def sign(tenant: UUID, ticket: UUID):
    payload = f"v1:{tenant}:{ticket}"
    key = os.environ["TICKET_SIGNING_KEY"].encode()
    if len(key) < 32:
        raise ValueError("Missing signing key")
    return payload + ":" + hmac.digest(key, payload.encode(), "sha256").hex()


def verify(tenant: UUID, code: str):
    parts = code.split(":")
    if len(parts) != 4 or not code.isascii():
        raise ValueError("Invalid QR")
    ticket = UUID(parts[2])
    if not hmac.compare_digest(sign(tenant, ticket), code):
        raise ValueError("Invalid QR")
    return ticket


def artifact(tenant: UUID, ticket: UUID, content=None):
    key = f"{tenant}/{ticket}.pdf"
    bucket = os.getenv("TICKET_BUCKET")
    if bucket:
        import boto3
        client = boto3.client("s3", endpoint_url=os.getenv("TICKET_ENDPOINT") or None)
        if content is None:
            return client.get_object(Bucket=bucket, Key=key)["Body"].read()
        client.put_object(Bucket=bucket, Key=key, Body=content, ContentType="application/pdf")
    else:
        path = Path(os.getenv("TICKET_DIR", "/tickets")) / key
        if content is None:
            return path.read_bytes()
        path.parent.mkdir(parents=True, exist_ok=True)
        from tempfile import NamedTemporaryFile
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(content)
        os.replace(tmp.name, path)
