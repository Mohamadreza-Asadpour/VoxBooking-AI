"""Availability computation for a business day."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from app.booking.conflict_detection import compute_load, fetch_candidates
from app.booking.policies import BookingPolicyService
from app.core.security import BookingError
from app.models import Business, BusinessSettings
from app.schemas.reservations import AvailabilitySlot


@dataclass(frozen=True)
class DayContext:
    business: Business
    settings_row: BusinessSettings
    policy: BookingPolicyService
    party_size: int
    duration_minutes: int
    now_utc: datetime


class AvailabilityService:
    """Computes bookable slots for a business day, honouring hours + capacity."""

    def __init__(self, db: Session, business: Business, settings_row: BusinessSettings) -> None:
        self.db = db
        self.business = business
        self.settings_row = settings_row
        self.policy = BookingPolicyService(business, settings_row)

    def day_slots(
        self,
        *,
        day: date,
        party_size: int,
        duration_minutes: int | None = None,
        now_utc: datetime | None = None,
        include_unavailable: bool = True,
    ) -> list[AvailabilitySlot]:
        now_utc = now_utc or datetime.now(timezone.utc)
        duration = duration_minutes or self.settings_row.default_duration_minutes
        ctx = DayContext(
            business=self.business,
            settings_row=self.settings_row,
            policy=self.policy,
            party_size=party_size,
            duration_minutes=duration,
            now_utc=now_utc,
        )
        window = self.policy.hours.window_for(day)
        if window is None:
            return []

        open_local, close_local = window
        slots: list[AvailabilitySlot] = []
        step = timedelta(minutes=self.settings_row.slot_interval_minutes)
        cursor = open_local
        while cursor + timedelta(minutes=duration) <= close_local:
            slot_start_utc = self.policy.local_to_utc(cursor)
            slots.append(self._evaluate_slot(ctx, slot_start_utc, cursor))
            cursor += step
        if include_unavailable:
            return slots
        return [slot for slot in slots if slot.available]

    def next_available(
        self,
        *,
        start_utc: datetime,
        party_size: int,
        limit: int = 5,
        max_days: int | None = None,
    ) -> list[AvailabilitySlot]:
        """Nearest bookable slots at or after ``start_utc`` (business-local days)."""
        max_days = max_days or self.settings_row.max_days_ahead
        found: list[AvailabilitySlot] = []
        local_start = self.policy.to_local(start_utc)
        day = local_start.date()
        for _ in range(max_days + 1):
            slots = self.day_slots(
                day=day,
                party_size=party_size,
                include_unavailable=False,
                now_utc=start_utc,
            )
            for slot in slots:
                if slot.time >= start_utc:
                    found.append(slot)
                    if len(found) >= limit:
                        return found
            day += timedelta(days=1)
        return found

    # ------------------------------------------------------------------
    def _evaluate_slot(self, ctx: DayContext, slot_start_utc: datetime, local_start: datetime) -> AvailabilitySlot:
        check = ctx.policy.check(
            reserved_at_utc=slot_start_utc,
            party_size=ctx.party_size,
            duration_minutes=ctx.duration_minutes,
            now_utc=ctx.now_utc,
            enforce_hours=True,
            enforce_alignment=False,  # slots are generated on the grid already
        )
        if not check.allowed:
            return AvailabilitySlot(
                time=slot_start_utc,
                local_time=local_start.strftime("%H:%M"),
                available=False,
                remaining_capacity=0,
                reason=check.reason,
            )
        end_utc = slot_start_utc + timedelta(minutes=ctx.duration_minutes)
        candidates = fetch_candidates(
            self.db,
            business_id=ctx.business.id,
            start_utc=slot_start_utc,
            end_utc=end_utc,
        )
        load = compute_load(candidates, slot_start_utc, end_utc)
        capacity = ctx.settings_row.capacity_per_slot
        remaining = max(capacity - load, 0)
        return AvailabilitySlot(
            time=slot_start_utc,
            local_time=local_start.strftime("%H:%M"),
            available=remaining > 0,
            remaining_capacity=remaining,
            reason=None if remaining > 0 else "fully booked",
        )


def resolve_day(value: str | date, tzname: str) -> date:
    """Parse a YYYY-MM-DD string into a date (no timezone shifting)."""
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise BookingError(f"invalid date {value!r}; expected YYYY-MM-DD", code="invalid_date") from exc


def combine_day_time(day: date, hhmm: str, tzname: str) -> datetime:
    """Business-local wall time -> aware UTC datetime."""
    from zoneinfo import ZoneInfo

    hour_s, minute_s = hhmm.split(":")
    local = datetime.combine(day, time(int(hour_s), int(minute_s)), tzinfo=ZoneInfo(tzname))
    return local.astimezone(timezone.utc)
