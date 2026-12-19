import os
from dataclasses import dataclass
from uuid import UUID, uuid4

import jwt
import psycopg
from .limits import limit
from fastapi import Request, APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from libs.platform_common.tenant import tenant_scope
from . import provider, registry

router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    subject: UUID
    role: str
    tenant: UUID | None
    record: dict | None


def verify(token: str):
    try:
        claims = jwt.decode(token, provider.secret(), algorithms=["HS256"],
                            issuer=os.environ["AUTH_ISSUER"], audience="authenticated",
                            options={"require": ["exp", "iat", "iss", "sub", "aud"]})
        if claims.get("role") != "authenticated":
            raise ValueError
        subject = UUID(claims["sub"])
        meta = claims["app_metadata"]
        role = meta["role"]
        value = meta.get("tenant_id")
        if role in ("platform_admin", "attendee") and value is None:
            return subject, role, None
        if role in ("tenant_admin", "organizer_staff") and isinstance(value, str):
            return subject, role, UUID(value)
    except (jwt.InvalidTokenError, ValueError, TypeError, KeyError, OverflowError):
        pass
    raise HTTPException(401, "Invalid access token", headers={"WWW-Authenticate": "Bearer"})


async def current(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not auth:
        raise HTTPException(401, "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    subject, role, tenant = verify(auth.credentials)
    if await run_in_threadpool(registry.blocked, subject):
        raise HTTPException(403, "Account blocked")
    if tenant is None:
        yield Principal(subject, role, None, None)
        return
    with tenant_scope(tenant):
        record = await run_in_threadpool(registry.lookup, subject, tenant, role)
        if not record:
            raise HTTPException(403, "No active membership")
        request.state.tenant = tenant
        await limit(tenant, "organizer", 600)
        if request.method != "GET":
            await limit(tenant, "writes", 5000, 86400)
        yield Principal(subject, role, tenant, record)


def require(*roles):
    def check(user: Principal = Depends(current)):
        if user.role not in roles:
            raise HTTPException(403, "Insufficient permissions")
        return user
    return check


class Onboarding(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    config: registry.Settings
    admin: provider.Credentials


router.post("/auth/login")(provider.login)


@router.post("/auth/register", status_code=201)
def register(credentials: provider.Credentials):
    return {"subject": provider.provision(credentials, "attendee")}


@router.get("/me")
def me(user: Principal = Depends(current)):
    return {"subject": user.subject, "role": user.role, "tenant_id": user.tenant}


@router.post("/tenants", status_code=201)
def onboard(data: Onboarding, user: Principal = Depends(require("platform_admin"))):
    tenant = uuid4()
    try:
        with tenant_scope(tenant), registry.transaction() as db:
            registry.register(db, tenant, data.name, data.config)
            admin = provider.provision(data.admin, "tenant_admin", tenant)
            registry.bind(db, admin, tenant, "tenant_admin")
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(409, "Tenant already exists") from exc
    return {"tenant_id": tenant, "admin_id": admin, "config": data.config}


@router.post("/tenant/staff", status_code=201)
def staff(credentials: provider.Credentials, user: Principal = Depends(require("tenant_admin"))):
    with registry.transaction() as db:
        subject = provider.provision(credentials, "organizer_staff", user.tenant)
        registry.bind(db, subject, user.tenant, "organizer_staff")
    return {"subject": subject}


@router.get("/tenant")
def tenant(user: Principal = Depends(require("tenant_admin", "organizer_staff"))):
    return user.record


@router.put("/tenant/config")
def configure(config: registry.Settings, user: Principal = Depends(require("tenant_admin"))):
    return registry.update(user.tenant, config)


@router.get("/tenants")
def companies(user: Principal = Depends(require("platform_admin"))):
    return registry.directory()


@router.get("/moderation/users")
def accounts(user: Principal = Depends(require("platform_admin"))):
    blocked = registry.blocked_subjects()
    return [dict(item, blocked=item["id"] in blocked) for item in provider.directory()]


@router.get("/tenant/staff")
def team(user: Principal = Depends(require("tenant_admin"))):
    ids = registry.staff_ids()
    return [item for item in provider.directory() if item["id"] in ids
            and item["tenant_id"] == str(user.tenant) and item["role"] == "organizer_staff"]


@router.delete("/tenant/staff/{subject}")
def revoke(subject: UUID, user: Principal = Depends(require("tenant_admin"))):
    if not registry.remove_staff(subject):
        raise HTTPException(404, "Staff account unavailable")
    return {"removed": subject}


@router.put("/moderation/users/{subject}/block")
def moderate_user(subject: UUID, blocked: bool,
                  user: Principal = Depends(require("platform_admin"))):
    if subject == user.subject:
        raise HTTPException(409, "Cannot block your own account")
    registry.set_block(subject, blocked)
    return {"subject": subject, "blocked": blocked}
