"""Supabase Auth adapter. Privileged credentials never leave the gateway."""
import os
import time
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: SecretStr = Field(min_length=10, max_length=128)


def secret():
    value = os.environ.get("AUTH_JWT_SECRET", "")
    if len(value) < 32:
        raise HTTPException(503, "Auth not configured")
    return value


def request(path, credentials, metadata=None):
    body = {"email": credentials.email, "password": credentials.password.get_secret_value()}
    headers = {}
    if metadata is not None:
        token = jwt.encode({"role": "service_role", "exp": int(time.time()) + 60},
                           secret(), algorithm="HS256")
        headers["Authorization"] = f"Bearer {token}"
        body.update(app_metadata=metadata, email_confirm=True)
    try:
        response = httpx.post(os.environ["AUTH_URL"] + path, json=body, headers=headers,
                              timeout=5, trust_env=False)
        if response.status_code == 429:
            raise HTTPException(429, "Try again later")
        if response.status_code in (400, 409, 422):
            if metadata is None:
                raise HTTPException(401, "Invalid credentials")
            raise HTTPException(409, "Cannot provision this account")
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Auth unavailable") from exc


def provision(credentials, role, tenant=None):
    metadata = {"role": role}
    if tenant:
        metadata["tenant_id"] = str(tenant)
    return UUID(request("/admin/users", credentials, metadata)["id"])


def login(credentials: Credentials):
    result = request("/token?grant_type=password", credentials)
    return {key: result[key] for key in ("access_token", "token_type", "expires_in")}


def email(subject: UUID):
    token = jwt.encode({"role": "service_role", "exp": int(time.time()) + 60},
                       secret(), algorithm="HS256")
    response = httpx.get(os.environ["AUTH_URL"] + f"/admin/users/{subject}",
                         headers={"Authorization": f"Bearer {token}"}, timeout=5, trust_env=False)
    return response.raise_for_status().json()["email"]


def directory():
    token = jwt.encode({"role": "service_role", "exp": int(time.time()) + 60},
                       secret(), algorithm="HS256")
    users = []
    try:
        with httpx.Client(headers={"Authorization": f"Bearer {token}"}, trust_env=False) as api:
            page = 1
            while True:
                response = api.get(os.environ["AUTH_URL"] + "/admin/users",
                                   params={"page": page, "per_page": 100})
                batch = response.raise_for_status().json()["users"]
                for account in batch:
                    meta = account.get("app_metadata") or {}
                    users.append({"id": account["id"], "email": account.get("email", ""),
                                  "role": meta.get("role"), "tenant_id": meta.get("tenant_id")})
                if len(batch) < 100:
                    return users
                page += 1
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Directory unavailable") from exc
