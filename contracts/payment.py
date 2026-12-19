from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class PayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["success", "decline", "timeout", "5xx"] = "success"


class Charge(PayRequest):
    amount_minor: int = Field(strict=True, ge=0)
    refund_minor: int | None = Field(default=None, strict=True, ge=0)


class Scan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=300)
