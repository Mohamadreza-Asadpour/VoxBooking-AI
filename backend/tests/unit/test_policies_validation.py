"""Unit tests: booking policies, validation, and timezone handling."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.booking.policies import BusinessHours, _parse_hhmm
from app.booking.validation import (
    ensure_utc,
    normalize_phone,
    validate_email,
    validate_name,
)
from app.core.security import (
    InvalidCustomerError,
    OutsideOpeningHoursError,
    PolicyViolationError,
    ValidationError,
)

DEFAULT_HOURS = {
    "monday": {"open": "17:00", "close": "23:00", "closed": False},
    "tuesday": {"open": "17:00", "close": "23:00", "closed": False},
    "wednesday": {"open": "17:00", "close": "23:00", "closed": False},
    "thursday": {"open": "17:00", "close": "23:00", "closed": False},
    "friday": {"open": "17:00", "close": "23:30", "closed": False},
    "saturday": {"open": "12:00", "close": "23:30", "closed": False},
    "sunday": {"open": "00:00", "close": "00:00", "closed": True},
}


class TestBusinessHours:
    def test_parse(self):
        hours = BusinessHours(DEFAULT_HOURS, "UTC")
        assert hours.day_hours(datetime(2026, 12, 18).date()).open_time == time(17, 0)
        assert hours.day_hours(datetime(2026, 12, 20).date()).closed  # Sunday

    def test_window_closed_day(self):
        hours = BusinessHours(DEFAULT_HOURS, "UTC")
        assert hours.window_for(datetime(2026, 12, 20).date()) is None

    def test_timezone_conversion(self):
        hours = BusinessHours(DEFAULT_HOURS, "Asia/Tehran")
        utc_dt = datetime(2026, 12, 18, 15, 30, tzinfo=timezone.utc)
        local = hours.local_now(utc_dt)
        assert local.hour == 19  # UTC+3:30

    def test_invalid_hhmm(self):
        with pytest.raises(Exception):
            _parse_hhmm("25:99")


class TestPolicyChecks:
    def make_policy(self, tzname="UTC"):
        from app.models import Business, BusinessSettings

        business = Business(name="P", timezone=tzname)
        settings_row = BusinessSettings(business_id="x", opening_hours=DEFAULT_HOURS)
        return __import__("app.booking.policies", fromlist=["BookingPolicyService"]).BookingPolicyService(
            business, settings_row
        )

    def test_ok(self):
        policy = self.make_policy()
        at = datetime(2026, 12, 18, 19, 0, tzinfo=timezone.utc)
        now = at - timedelta(hours=2)
        policy.check(reserved_at_utc=at, party_size=4, duration_minutes=90, now_utc=now).raise_if_denied()

    def test_insufficient_notice(self):
        policy = self.make_policy()
        at = datetime.now(timezone.utc) + timedelta(minutes=10)
        with pytest.raises(PolicyViolationError):
            policy.check(
                reserved_at_utc=at,
                party_size=4,
                duration_minutes=90,
                now_utc=datetime.now(timezone.utc),
            ).raise_if_denied()

    def test_party_size_bounds(self):
        policy = self.make_policy()
        at = datetime(2026, 12, 18, 19, 0, tzinfo=timezone.utc)
        with pytest.raises(PolicyViolationError):
            policy.check(
                reserved_at_utc=at,
                party_size=99,
                duration_minutes=90,
                now_utc=at - timedelta(hours=2),
            ).raise_if_denied()

    def test_sunday_closed(self):
        policy = self.make_policy()
        at = datetime(2026, 12, 20, 19, 0, tzinfo=timezone.utc)  # Sunday
        with pytest.raises(OutsideOpeningHoursError):
            policy.check(
                reserved_at_utc=at,
                party_size=2,
                duration_minutes=90,
                now_utc=at - timedelta(days=2),
            ).raise_if_denied()

    def test_after_hours(self):
        policy = self.make_policy()
        at = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)  # Friday noon
        with pytest.raises(OutsideOpeningHoursError):
            policy.check(
                reserved_at_utc=at,
                party_size=2,
                duration_minutes=90,
                now_utc=at - timedelta(days=2),
            ).raise_if_denied()

    def test_slot_alignment(self):
        policy = self.make_policy()
        at = datetime(2026, 12, 18, 19, 10, tzinfo=timezone.utc)
        with pytest.raises(PolicyViolationError):
            policy.check(
                reserved_at_utc=at,
                party_size=2,
                duration_minutes=90,
                now_utc=at - timedelta(hours=2),
            ).raise_if_denied()

    def test_past_date(self):
        policy = self.make_policy()
        at = datetime.now(timezone.utc) - timedelta(days=1)
        with pytest.raises(PolicyViolationError):
            policy.check(
                reserved_at_utc=at,
                party_size=2,
                duration_minutes=90,
                now_utc=datetime.now(timezone.utc),
            ).raise_if_denied()


class TestValidation:
    def test_names(self):
        assert validate_name("  Sara Mousavi ") == "Sara Mousavi"
        with pytest.raises(InvalidCustomerError):
            validate_name("A")
        with pytest.raises(InvalidCustomerError):
            validate_name("Bad1Name")

    def test_phones(self):
        assert normalize_phone("+1 (555) 123-4567") == "+15551234567"
        assert normalize_phone(None) is None
        with pytest.raises(InvalidCustomerError):
            normalize_phone("12")
        with pytest.raises(InvalidCustomerError):
            normalize_phone("abc-def-ghij")

    def test_emails(self):
        assert validate_email("User@Example.COM ") == "user@example.com"
        with pytest.raises(InvalidCustomerError):
            validate_email("not-an-email")

    def test_ensure_utc(self):
        aware = datetime(2026, 12, 18, 19, 0, tzinfo=ZoneInfo("Asia/Tehran"))
        assert ensure_utc(aware).utcoffset().total_seconds() == 0
        with pytest.raises(ValidationError):
            ensure_utc(datetime(2026, 12, 18, 19, 0))
