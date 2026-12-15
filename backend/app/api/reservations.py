"""Reservation endpoints (list, create, availability, read, update, cancel)."""

from __future__ import annotations

from datetime import date as date_type

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.booking.service import BookingService
from app.core.config import Settings, get_settings
from app.crm.sync import CRMSyncService
from app.models import ReservationStatus
from app.schemas.common import Page
from app.schemas.reservations import (
    AvailabilityResponse,
    ReservationCreate,
    ReservationHistoryRead,
    ReservationRead,
    ReservationUpdate,
)

router = APIRouter(prefix="/reservations", tags=["reservations"])


def _service(db: Session, settings: Settings) -> BookingService:
    return BookingService(db, settings)


@router.get("/availability", response_model=AvailabilityResponse)
def availability(
    date: date_type = Query(..., description="Business-local date (YYYY-MM-DD)"),
    party_size: int = Query(2, ge=1, le=40),
    duration_minutes: int | None = Query(None, ge=15, le=480),
    db: Session = Depends(get_db),
):
    service = _service(db, get_settings())
    return service.availability(day=date, party_size=party_size, duration_minutes=duration_minutes)


@router.get("", response_model=Page[ReservationRead])
def list_reservations(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    status_filter: list[str] | None = Query(None, alias="status"),
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    customer_id: str | None = None,
    q: str | None = Query(None, max_length=80),
    sort: str = Query("reserved_at", pattern="^(reserved_at|created_at|party_size|status|reference)$"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    upcoming: bool = Query(False),
    db: Session = Depends(get_db),
):
    service = _service(db, get_settings())
    rows, total = service.list_reservations(
        page=page,
        page_size=page_size,
        status=status_filter,
        date_from=date_from,
        date_to=date_to,
        customer_id=customer_id,
        search=q,
        sort=sort,
        order=order,
        upcoming_only=upcoming,
    )
    return Page.build(
        items=[ReservationRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ReservationRead, status_code=status.HTTP_201_CREATED)
def create_reservation(
    command: ReservationCreate,
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    settings = get_settings()
    service = _service(db, settings)
    reservation = service.create(command, actor="api")
    # Post-commit CRM mirror (failure-isolated).
    try:
        CRMSyncService(db, settings).record_booking_event(
            customer_id=reservation.customer_id,
            event="reservation_created",
            summary=f"Reservation {reservation.reference} created ({reservation.party_size} guests)",
        )
        db.commit()
    except Exception:
        db.rollback()
    return ReservationRead.model_validate(reservation)


@router.get("/{ref_or_id}", response_model=ReservationRead)
def get_reservation(
    ref_or_id: str,
    db: Session = Depends(get_db),
):
    service = _service(db, get_settings())
    try:
        reservation = service.get(ref_or_id)
    except Exception:
        reservation = service.get_by_reference(ref_or_id)
    return ReservationRead.model_validate(reservation)


@router.get("/{ref_or_id}/history", response_model=list[ReservationHistoryRead])
def reservation_history(
    ref_or_id: str,
    db: Session = Depends(get_db),
):
    service = _service(db, get_settings())
    try:
        reservation = service.get(ref_or_id)
    except Exception:
        reservation = service.get_by_reference(ref_or_id)
    return [ReservationHistoryRead.model_validate(entry) for entry in reservation.history]


@router.patch("/{ref_or_id}", response_model=ReservationRead)
def update_reservation(
    ref_or_id: str,
    command: ReservationUpdate,
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    settings = get_settings()
    service = _service(db, settings)
    try:
        reservation = service.get(ref_or_id)
    except Exception:
        reservation = service.get_by_reference(ref_or_id)
    updated = service.update(reservation.id, command, actor="admin" if command.confirmed else "api")
    return ReservationRead.model_validate(updated)


@router.post("/{ref_or_id}/cancel", response_model=ReservationRead)
def cancel_reservation(
    ref_or_id: str,
    reason: str | None = Query(None, max_length=300),
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    settings = get_settings()
    service = _service(db, settings)
    try:
        reservation = service.get(ref_or_id)
    except Exception:
        reservation = service.get_by_reference(ref_or_id)
    cancelled = service.cancel(reservation.id, reason=reason, actor="admin")
    try:
        CRMSyncService(db, settings).record_booking_event(
            customer_id=cancelled.customer_id,
            event="reservation_cancelled",
            summary=f"Reservation {cancelled.reference} cancelled",
        )
        db.commit()
    except Exception:
        db.rollback()
    return ReservationRead.model_validate(cancelled)


__all__ = ["ReservationStatus", "router"]
