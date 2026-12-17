from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from .tenant import tenant_id


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    tenant_id: UUID = Field(default_factory=tenant_id)
    event_type: Annotated[str, Field(min_length=1)]
    version: Annotated[int, Field(strict=True, ge=1)]
    occurred_at: AwareDatetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: dict[str, JsonValue]
