from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class HoldRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    ticket_type_id: UUID
    quantity: int = Field(gt=0, le=1000000, strict=True)


class HoldReceipt(BaseModel):
    order_id: UUID
    expires_at: datetime
    quantity: int
    total_minor: int
    currency: str
