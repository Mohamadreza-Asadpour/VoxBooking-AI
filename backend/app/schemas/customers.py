"""Customer CRM schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel
from app.schemas.reservations import ReservationRead


def normalize_phone(value: str) -> str | None:
    """Normalise international/mobile numbers; returns None when invalid.

    Accepts Persian/Arabic digits, spaces, dashes and parentheses; keeps a
    leading ``+``. A bare Iranian mobile without the leading zero
    (9xxxxxxxxx) gets one added.
    """
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    cleaned = (value or "").translate(table).strip()
    if not cleaned:
        return None
    plus = cleaned.startswith("+")
    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if not 7 <= len(digits) <= 15:
        return None
    if not plus and len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    return ("+" if plus else "") + digits


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    preferred_language: str = Field(default="en", max_length=8)
    notes: str | None = Field(default=None, max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    vip: bool = False

    @model_validator(mode="after")
    def _require_contact(self) -> CustomerCreate:
        if not (self.phone or self.email):
            raise ValueError("a customer needs at least a phone number or an email address")
        return self


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    preferred_language: str | None = Field(default=None, max_length=8)
    notes: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = None
    vip: bool | None = None


class CustomerRead(ORMModel):
    id: str
    name: str
    phone: str | None = None
    email: str | None = None
    preferred_language: str
    tags: list[Any] = Field(default_factory=list)
    vip: bool
    notes: str | None = None
    crm_external_id: str | None = None
    last_interaction_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CustomerStats(BaseModel):
    reservations_total: int = 0
    reservations_upcoming: int = 0
    reservations_cancelled: int = 0
    conversations_total: int = 0
    last_visit_at: datetime | None = None


class CustomerNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    author: str = Field(default="admin", max_length=20)


class CustomerNoteRead(ORMModel):
    id: str
    author: str
    body: str
    created_at: datetime


class CustomerDetail(CustomerRead):
    stats: CustomerStats = Field(default_factory=CustomerStats)
    reservations: list[ReservationRead] = Field(default_factory=list)
    notes_history: list[CustomerNoteRead] = Field(default_factory=list)


class ConversationBrief(ORMModel):
    """Customer-scoped conversation summary for CRM views."""

    id: str
    session_id: str
    language: str
    mode: str
    status: str
    outcome: str | None = None
    started_at: datetime
    message_count: int
