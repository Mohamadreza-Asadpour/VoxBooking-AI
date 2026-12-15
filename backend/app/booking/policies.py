"""Business opening-hours parsing and booking policy enforcement.

All hour strings are interpreted in the business timezone (never the server
timezone). Windows that cross midnight are supported.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.security import (
    BookingError,
    OutsideOpeningHoursError,
    PolicyViolationError,
)
from app.models import Business, BusinessSettings

WEEKDAY_NAMES = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

_HHMM_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


@dataclass(frozen=True)
class DayHours:
    """One weekday schedule in business-local time."""

    weekday: str
    open_time: time
    close_time: time
    closed: bool

    @property
    def crosses_midnight(self) -> bool:
        return not self.closed and self.close_time <= self.open_time


class BusinessHours:
    """Parsed weekly schedule with local-time window queries."""

    def __init__(self, opening_hours: dict, tz: str | ZoneInfo) -> None:
        self.tz = ZoneInfo(tz) if isinstance(tz, str) else tz
        self.days: dict[str, DayHours] = {}
        for name in WEEKDAY_NAMES:
            raw = opening_hours.get(name) or {}
            self.days[name] = DayHours(
                weekday=name,
                open_time=_parse_hhmm(raw.get("open", "00:00")),
                close_time=_parse_hhmm(raw.get("close", "00:00")),
                closed=bool(raw.get("closed", False)) or raw.get("open") in (None, ""),
            )

    def day_hours(self, day: date) -> DayHours:
        return self.days[WEEKDAY_NAMES[day.weekday()]]

    def local_now(self, now_utc: datetime) -> datetime:
        return now_utc.astimezone(self.tz)

    def window_for(self, day: date) -> tuple[datetime, datetime] | None:
        """Business-local open window for a calendar day, else None if closed."""
        hours = self.day_hours(day)
        if hours.closed:
            return None
        start = datetime.combine(day, hours.open_time, tzinfo=self.tz)
        end = datetime.combine(day, hours.close_time, tzinfo=self.tz)
        if hours.crosses_midnight:
            end += timedelta(days=1)
        return start, end

    def is_open_at(self, local_dt: datetime) -> bool:
        window = self.window_for(local_dt.date())
        if window is None:
            return False
        return window[0] <= local_dt < window[1]


def _parse_hhmm(value: str) -> time:
    match = _HHMM_RE.match(str(value or "").strip())
    if not match:
        raise BookingError(f"invalid opening-hours value: {value!r}", code="invalid_opening_hours")
    hour, minute = int(match.group(1)), int(match.group(2))
    return time(hour=hour, minute=minute)


@dataclass(frozen=True)
class PolicyCheck:
    allowed: bool
    code: str | None = None
    reason: str | None = None

    def raise_if_denied(self) -> None:
        if self.allowed:
            return
        if self.code == "outside_opening_hours":
            raise OutsideOpeningHoursError(self.reason or "outside opening hours")
        raise PolicyViolationError(self.reason or "booking policy violation", code=self.code)


class BookingPolicyService:
    """Enforces party size, notice, horizon, slot alignment and opening hours."""

    def __init__(self, business: Business, business_settings: BusinessSettings) -> None:
        self.business = business
        self.settings_row = business_settings
        self.hours = BusinessHours(business_settings.opening_hours, business.timezone)
        self.tz = self.hours.tz

    # ------------------------------------------------------------------ utils
    def to_local(self, dt_utc: datetime) -> datetime:
        if dt_utc.tzinfo is None:
            raise BookingError("reservation time must be timezone-aware", code="naive_datetime")
        return dt_utc.astimezone(self.tz)

    def local_to_utc(self, local_dt: datetime) -> datetime:
        if local_dt.tzinfo is None:
            local_dt = local_dt.replace(tzinfo=self.tz)
        return local_dt.astimezone(timezone.utc)

    # ---------------------------------------------------------------- checks
    def check(
        self,
        *,
        reserved_at_utc: datetime,
        party_size: int,
        duration_minutes: int,
        now_utc: datetime,
        enforce_hours: bool = True,
        enforce_alignment: bool = True,
    ) -> PolicyCheck:
        row = self.settings_row
        local_dt = self.to_local(reserved_at_utc)
        local_now = self.to_local(now_utc)

        if party_size < row.min_party_size or party_size > row.max_party_size:
            return PolicyCheck(
                False,
                "party_size_out_of_range",
                f"party size must be between {row.min_party_size} and {row.max_party_size} guests",
            )

        if duration_minutes < 15 or duration_minutes > 480:
            return PolicyCheck(False, "invalid_duration", "duration must be 15–480 minutes")

        days_ahead = (local_dt.date() - local_now.date()).days
        if days_ahead > row.max_days_ahead:
            return PolicyCheck(
                False,
                "too_far_ahead",
                f"reservations are accepted up to {row.max_days_ahead} days ahead",
            )
        if days_ahead < 0:
            return PolicyCheck(False, "past_date", "the requested date is in the past")

        notice = reserved_at_utc - now_utc
        if notice < timedelta(minutes=row.min_notice_minutes):
            return PolicyCheck(
                False,
                "insufficient_notice",
                f"reservations need at least {row.min_notice_minutes} minutes of notice",
            )

        if enforce_alignment:
            minutes_into_day = local_dt.hour * 60 + local_dt.minute
            if minutes_into_day % row.slot_interval_minutes != 0:
                return PolicyCheck(
                    False,
                    "slot_alignment",
                    f"start times must align to the booking grid (every {row.slot_interval_minutes} minutes)",
                )

        if enforce_hours:
            window = self.hours.window_for(local_dt.date())
            if window is None:
                return PolicyCheck(False, "outside_opening_hours", "the business is closed that day")
            open_at, close_at = window
            end = local_dt + timedelta(minutes=duration_minutes)
            if not (open_at <= local_dt < close_at):
                return PolicyCheck(
                    False,
                    "outside_opening_hours",
                    f"opening hours are {open_at:%H:%M}–{close_at:%H:%M} ({local_dt:%A} business time)",
                )
            if end > close_at:
                return PolicyCheck(
                    False,
                    "outside_opening_hours",
                    "the reservation would end after closing time",
                )

        return PolicyCheck(True)
