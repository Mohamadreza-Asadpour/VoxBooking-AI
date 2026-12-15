"""Pydantic v2 request/response schemas."""

from app.schemas.common import ErrorBody, ErrorResponse, Page
from app.schemas.customers import (
    CustomerCreate,
    CustomerDetail,
    CustomerNoteCreate,
    CustomerNoteRead,
    CustomerRead,
    CustomerStats,
    CustomerUpdate,
)
from app.schemas.reservations import (
    AvailabilityResponse,
    AvailabilitySlot,
    CustomerInline,
    ReservationCreate,
    ReservationHistoryRead,
    ReservationRead,
    ReservationUpdate,
)

__all__ = [
    "AvailabilityResponse",
    "AvailabilitySlot",
    "CustomerCreate",
    "CustomerDetail",
    "CustomerInline",
    "CustomerNoteCreate",
    "CustomerNoteRead",
    "CustomerRead",
    "CustomerStats",
    "CustomerUpdate",
    "ErrorBody",
    "ErrorResponse",
    "Page",
    "ReservationCreate",
    "ReservationHistoryRead",
    "ReservationRead",
    "ReservationUpdate",
]
