"""Support ticket request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.support import TicketCategory, TicketPriority, TicketStatus
from app.schemas.common import ORMModel


class TicketCreate(BaseModel):
    """Public ticket creation (chat widget, voice assistant, API)."""

    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)
    customer_id: str | None = Field(default=None, max_length=32)
    conversation_id: str | None = Field(default=None, max_length=32)
    language: str = Field(default="en", max_length=8)
    priority: str = Field(default=TicketPriority.NORMAL)
    category: str = Field(default=TicketCategory.OTHER)
    created_via: str = Field(default="chat", max_length=20)

    @model_validator(mode="after")
    def _check_enums(self) -> TicketCreate:
        if self.priority not in TicketPriority.ALL:
            raise ValueError(f"priority must be one of: {', '.join(TicketPriority.ALL)}")
        if self.category not in TicketCategory.ALL:
            raise ValueError(f"category must be one of: {', '.join(TicketCategory.ALL)}")
        return self


class TicketMessageRead(ORMModel):
    id: str
    author_type: str
    author_name: str | None = None
    body: str
    is_internal_note: bool = False
    created_at: datetime


class TicketRead(ORMModel):
    """Staff view — includes internal metadata."""

    id: str
    tracking_code: str
    subject: str
    body: str
    status: str
    priority: str
    category: str
    language: str
    customer_id: str | None
    conversation_id: str | None
    assigned_agent_id: str | None
    created_via: str
    created_at: datetime
    updated_at: datetime
    first_responded_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    meta: dict[str, Any] | None


class TicketCustomerRead(ORMModel):
    """Customer view — never exposes internal notes or staff bookkeeping."""

    tracking_code: str
    subject: str
    status: str
    priority: str
    category: str
    language: str
    created_at: datetime
    updated_at: datetime
    messages: list[TicketMessageRead] = Field(default_factory=list)


class TicketUpdate(BaseModel):
    """Staff ticket mutation."""

    status: str | None = None
    priority: str | None = None
    category: str | None = None
    assigned_agent_id: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def _check_enums(self) -> TicketUpdate:
        if self.status is not None and self.status not in TicketStatus.ALL:
            raise ValueError(f"status must be one of: {', '.join(TicketStatus.ALL)}")
        if self.priority is not None and self.priority not in TicketPriority.ALL:
            raise ValueError(f"priority must be one of: {', '.join(TicketPriority.ALL)}")
        if self.category is not None and self.category not in TicketCategory.ALL:
            raise ValueError(f"category must be one of: {', '.join(TicketCategory.ALL)}")
        return self


class TicketReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=8000)
    is_internal_note: bool = False


__all__ = [
    "TicketCreate",
    "TicketCustomerRead",
    "TicketMessageRead",
    "TicketRead",
    "TicketReplyRequest",
    "TicketUpdate",
]
