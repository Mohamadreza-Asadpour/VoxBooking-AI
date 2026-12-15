"""Conflict detection: duplicate bookings and slot capacity.

Overlap checks deliberately run on candidate rows pulled into Python: it keeps
the arithmetic portable across SQLite (dev/tests) and PostgreSQL (production),
and candidate sets are small (bounded by one business and one time window).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Customer, Reservation, ReservationStatus

MAX_DURATION_FALLBACK_MINUTES = 480


@dataclass(frozen=True)
class SlotReservation:
    reservation_id: str
    start_utc: datetime
    end_utc: datetime
    party_size: int


def fetch_candidates(
    db: Session,
    *,
    business_id: str,
    start_utc: datetime,
    end_utc: datetime,
    max_duration_minutes: int = MAX_DURATION_FALLBACK_MINUTES,
    exclude_reservation_id: str | None = None,
) -> list[SlotReservation]:
    """Active reservations that *could* overlap [start, end)."""
    earliest = start_utc - timedelta(minutes=max_duration_minutes)
    stmt = (
        select(Reservation)
        .where(Reservation.business_id == business_id)
        .where(Reservation.status.in_(ReservationStatus.ACTIVE))
        .where(Reservation.reserved_at >= earliest)
        .where(Reservation.reserved_at < end_utc)
    )
    if exclude_reservation_id:
        stmt = stmt.where(Reservation.id != exclude_reservation_id)
    rows = db.execute(stmt).scalars().all()
    return [
        SlotReservation(
            reservation_id=row.id,
            start_utc=row.reserved_at,
            end_utc=row.reserved_at + timedelta(minutes=row.duration_minutes),
            party_size=row.party_size,
        )
        for row in rows
    ]


def overlaps(start_utc: datetime, end_utc: datetime, candidate: SlotReservation) -> bool:
    """Half-open interval intersection: [start, end) vs [c.start, c.end)."""
    return candidate.start_utc < end_utc and candidate.end_utc > start_utc


def compute_load(candidates: list[SlotReservation], start_utc: datetime, end_utc: datetime) -> int:
    return sum(1 for c in candidates if overlaps(start_utc, end_utc, c))


def compute_seats(candidates: list[SlotReservation], start_utc: datetime, end_utc: datetime) -> int:
    return sum(c.party_size for c in candidates if overlaps(start_utc, end_utc, c))


def slot_load(
    db: Session,
    *,
    business_id: str,
    start_utc: datetime,
    end_utc: datetime,
    exclude_reservation_id: str | None = None,
) -> int:
    """Count of active reservations overlapping the requested interval."""
    candidates = fetch_candidates(
        db,
        business_id=business_id,
        start_utc=start_utc,
        end_utc=end_utc,
        exclude_reservation_id=exclude_reservation_id,
    )
    return compute_load(candidates, start_utc, end_utc)


def find_duplicate_reservation(
    db: Session,
    *,
    business_id: str,
    customer_id: str,
    start_utc: datetime,
    duration_minutes: int,
    window_minutes: int = 60,
) -> Reservation | None:
    """Same customer with an active reservation near the requested time."""
    low = start_utc - timedelta(minutes=window_minutes)
    high = start_utc + timedelta(minutes=window_minutes + duration_minutes)
    stmt = (
        select(Reservation)
        .where(Reservation.business_id == business_id)
        .where(Reservation.customer_id == customer_id)
        .where(Reservation.status.in_(ReservationStatus.ACTIVE))
        .where(Reservation.reserved_at >= low)
        .where(Reservation.reserved_at <= high)
        .order_by(Reservation.reserved_at)
    )
    return db.execute(stmt).scalars().first()


def duplicate_by_identity(
    db: Session,
    *,
    business_id: str,
    start_utc: datetime,
    phone: str | None = None,
    email: str | None = None,
    name: str | None = None,
) -> Reservation | None:
    """Cross-customer duplicate guard matching phone/email/name near the time."""
    if not (phone or email or name):
        return None
    low = start_utc - timedelta(minutes=60)
    high = start_utc + timedelta(minutes=180)
    conditions = []
    if phone:
        conditions.append(Customer.phone == phone)
    if email:
        conditions.append(Customer.email == email)
    if name:
        conditions.append(func.lower(Customer.name) == name.strip().lower())
    stmt = (
        select(Reservation)
        .join(Customer, Reservation.customer_id == Customer.id)
        .where(Reservation.business_id == business_id)
        .where(Reservation.status.in_(ReservationStatus.ACTIVE))
        .where(Reservation.reserved_at >= low)
        .where(Reservation.reserved_at <= high)
        .where(or_(*conditions))
        .order_by(Reservation.reserved_at)
    )
    return db.execute(stmt).scalars().first()
