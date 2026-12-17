"""HTTP wire formats shared by the gateway and Catalog."""
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Action = Literal["approve", "suspend", "remove"]
Label = Annotated[str, Field(min_length=1, max_length=100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Details(Input):
    title: Label
    description: str = Field(default="", max_length=4000)
    starts_at: AwareDatetime
    category: Label
    city: Label


class Ticket(Input):
    name: Label
    price_minor: int = Field(strict=True, ge=0, le=100_000_000)
    capacity: int = Field(strict=True, gt=0, le=1_000_000)


class TicketView(Ticket):
    id: UUID


class Event(Details):
    id: UUID
    tenant_id: UUID
    state: Literal["draft", "published", "suspended", "cancelled"]
    tickets: list[TicketView]


class Search(Input):
    q: str | None = Field(default=None, max_length=150)
    day: date | None = None
    category: Label | None = None
    city: Label | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class Listing(BaseModel):
    service: Literal["catalog"] = "catalog"
    events: list[Event]
    tenant_id: UUID | None = None
