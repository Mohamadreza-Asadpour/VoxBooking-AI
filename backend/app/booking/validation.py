"""Domain validation helpers (customer details, datetimes)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.security import InvalidCustomerError, ValidationError

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9 ()\-.]{7,20}$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def clean_text(value: str, *, field: str, max_length: int = 500) -> str:
    """Trim and sanity-check free text; strips control characters."""
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string", code=f"invalid_{field}")
    cleaned = CONTROL_CHARS_RE.sub("", value).strip()
    if not cleaned:
        raise ValidationError(f"{field} must not be empty", code=f"invalid_{field}")
    if len(cleaned) > max_length:
        raise ValidationError(f"{field} exceeds {max_length} characters", code=f"invalid_{field}")
    return cleaned


def validate_name(name: str) -> str:
    cleaned = clean_text(name, field="name", max_length=120)
    if len(cleaned) < 2:
        raise InvalidCustomerError("name must contain at least 2 characters")
    if any(ch.isdigit() for ch in cleaned):
        raise InvalidCustomerError("name must not contain digits")
    return cleaned


def normalize_phone(phone: str | None) -> str | None:
    """Normalise to E.164-ish: keep leading +, strip separators."""
    if phone is None:
        return None
    cleaned = phone.strip()
    if not cleaned:
        return None
    if not PHONE_RE.match(cleaned):
        raise InvalidCustomerError(f"invalid phone number: {phone!r} (use digits with optional + and separators)")
    digits = re.sub(r"[ ()\-.]", "", cleaned)
    if len(re.sub(r"\D", "", digits)) < 7:
        raise InvalidCustomerError("phone number has too few digits")
    return digits


def validate_email(email: str | None) -> str | None:
    if email is None:
        return None
    cleaned = email.strip().lower()
    if not cleaned:
        return None
    if len(cleaned) > 255 or not EMAIL_RE.match(cleaned):
        raise InvalidCustomerError(f"invalid email address: {email!r}")
    return cleaned


def ensure_utc(value: datetime, *, field: str = "reserved_at") -> datetime:
    """Coerce to timezone-aware UTC. Naive datetimes are rejected explicitly."""
    if value.tzinfo is None:
        raise ValidationError(
            f"{field} must include a timezone offset (ISO-8601, e.g. 2026-01-02T19:00:00Z)",
            code="naive_datetime",
        )
    return value.astimezone(timezone.utc)


def resolve_timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationError(f"unknown timezone: {name!r}", code="invalid_timezone") from exc
