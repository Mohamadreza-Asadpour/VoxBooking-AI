"""Application errors and security helpers.

* A single exception hierarchy carries HTTP status + machine readable codes so
  API handlers and AI tools surface identical, structured error payloads.
* Security helpers implement PBKDF2 password hashing (stdlib only — no extra
  dependency), constant-time comparisons, and admin-token verification.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any

# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
DEFAULT_ERROR_CODE = "internal_error"


class AppError(Exception):
    """Base error with an HTTP status, machine code and safe user message."""

    status_code: int = 500
    code: str = DEFAULT_ERROR_CODE

    def __init__(self, message: str, *, code: str | None = None, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details = details

    def to_payload(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
        }


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_required"


class AuthorizationError(AppError):
    status_code = 403
    code = "forbidden"


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"


# ---------------------------------------------------------------------------
# Booking-domain errors (kept separate for precise tool/API messaging)
# ---------------------------------------------------------------------------
class BookingError(AppError):
    status_code = 400
    code = "booking_error"


class ReservationNotFoundError(NotFoundError):
    code = "reservation_not_found"


class CustomerNotFoundError(NotFoundError):
    code = "customer_not_found"


class InvalidCustomerError(BookingError):
    code = "invalid_customer"


class SlotUnavailableError(BookingError):
    status_code = 409
    code = "slot_unavailable"


class DuplicateBookingError(ConflictError):
    code = "duplicate_booking"


class OutsideOpeningHoursError(BookingError):
    code = "outside_opening_hours"


class PolicyViolationError(BookingError):
    code = "policy_violation"


# ---------------------------------------------------------------------------
# Security helpers (stdlib only, Python 3.10 compatible)
# ---------------------------------------------------------------------------
PBKDF2_ITERATIONS = 240_000


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256. Returns ``salt:hash`` hex."""
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time password verification against a ``salt:hash`` string."""
    try:
        salt_hex, digest_hex = stored.split(":", 1)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), PBKDF2_ITERATIONS)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, AttributeError):
        return False


def constant_time_equals(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return False
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def new_resource_id() -> str:
    """URL-safe random identifier for database primary keys."""
    return secrets.token_hex(16)


def new_booking_reference() -> str:
    """Human friendly booking reference, e.g. ``VX-7KQ4M2``.

    Ambiguous characters (0/O/1/I) are excluded from the alphabet.
    """
    alphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
    body = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"VX-{body}"


def new_ticket_tracking_code(year: int | None = None) -> str:
    """Support ticket tracking number, e.g. ``SUP-2026-7K92XQ``.

    Uniqueness is enforced by a DB unique constraint; callers retry on the
    (extremely unlikely) collision.
    """
    from datetime import datetime, timezone

    year = year or datetime.now(timezone.utc).year
    alphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
    body = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"SUP-{year}-{body}"
