"""Reservation request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class CustomerInline(BaseModel):
    """Customer details supplied inline when creating a reservation."""

    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    preferred_language: str | None = Field(default=None, max_length=8)

    @model_validator(mode="after")
    def _require_contact(self) -> CustomerInline:
        if not (self.phone or self.email):
            raise ValueError("customer must include a phone number or an email address")
        return self


class ReservationCreate(BaseModel):
    """Command to create a reservation (used by the API and the AI tools)."""

    party_size: int = Field(ge=1, le=40)
    reserved_at: datetime
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    customer: CustomerInline | None = None
    customer_id: str | None = None
    occasion: str | None = Field(default=None, max_length=80)
    special_requests: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None)
    source: str = Field(default="api", max_length=20)
    conversation_id: str | None = None
    skip_policy_checks: bool = Field(
        default=False,
        description="Admin-only escape hatch; validated at the API layer.",
    )

    @model_validator(mode="after")
    def _require_customer(self) -> ReservationCreate:
        if self.customer is None and self.customer_id is None:
            raise ValueError("provide either 'customer' details or an existing 'customer_id'")
        return self


class ReservationUpdate(BaseModel):
    """Partial update of a reservation. ``None`` fields are left untouched."""

    party_size: int | None = Field(default=None, ge=1, le=40)
    reserved_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    occasion: str | None = Field(default=None, max_length=80)
    special_requests: str | None = Field(default=None, max_length=500)
    status: str | None = None
    confirmed: bool | None = Field(
        default=None,
        description="Explicit user confirmation gate for AI-driven updates.",
    )


class CustomerBrief(ORMModel):
    id: str
    name: str
    phone: str | None = None
    email: str | None = None
    vip: bool = False


class ReservationRead(ORMModel):
    id: str
    reference: str
    business_id: str
    party_size: int
    reserved_at: datetime
    duration_minutes: int
    status: str
    source: str
    occasion: str | None = None
    special_requests: str | None = None
    conversation_id: str | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    confirmed_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    customer: CustomerBrief | None = None


class ReservationHistoryRead(ORMModel):
    id: str
    actor: str
    action: str
    detail: dict[str, Any] | None = None
    created_at: datetime


class AvailabilitySlot(BaseModel):
    """One candidate time slot on a business day."""

    time: datetime
    local_time: str
    available: bool
    remaining_capacity: int
    reason: str | None = None


class AvailabilityResponse(BaseModel):
    date: str
    business_timezone: str
    party_size: int
    duration_minutes: int
    slots: list[AvailabilitySlot]
