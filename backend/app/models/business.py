"""Business, business settings, and admin user models."""

from __future__ import annotations

from typing import Any, ClassVar

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class Business(Base, IdMixin, TimestampMixin):
    """A tenant of the platform (e.g. one restaurant)."""

    __tablename__ = "businesses"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    industry: Mapped[str] = mapped_column(String(40), default="restaurant", nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    address: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    settings: Mapped[BusinessSettings | None] = relationship(
        back_populates="business", uselist=False, cascade="all, delete-orphan"
    )
    customers: Mapped[list[Customer]] = relationship(
        back_populates="business", cascade="all, delete-orphan", passive_deletes=True
    )
    reservations: Mapped[list[Reservation]] = relationship(
        back_populates="business", cascade="all, delete-orphan", passive_deletes=True
    )


class BusinessSettings(Base, IdMixin, TimestampMixin):
    """Operating configuration for one business (booking rules + AI config)."""

    __tablename__ = "business_settings"
    __table_args__ = (UniqueConstraint("business_id", name="uq_business_settings_business"),)

    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Opening hours per weekday: {"monday": {"open": "17:00", "close": "23:00",
    # "closed": false}, ...} — times are interpreted in the business timezone.
    opening_hours: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    # Booking rules
    slot_interval_minutes: Mapped[int] = mapped_column(default=30, nullable=False)
    default_duration_minutes: Mapped[int] = mapped_column(default=90, nullable=False)
    min_party_size: Mapped[int] = mapped_column(default=1, nullable=False)
    max_party_size: Mapped[int] = mapped_column(default=12, nullable=False)
    max_days_ahead: Mapped[int] = mapped_column(default=60, nullable=False)
    min_notice_minutes: Mapped[int] = mapped_column(default=60, nullable=False)
    cancellation_cutoff_hours: Mapped[int] = mapped_column(default=2, nullable=False)
    capacity_per_slot: Mapped[int] = mapped_column(default=6, nullable=False)

    # Localisation
    default_language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    supported_languages: Mapped[list[Any]] = mapped_column(JSON, default=lambda: ["en", "fa"], nullable=False)

    # AI assistant configuration (no secrets — provider keys live in env only)
    assistant_name: Mapped[str] = mapped_column(String(80), default="Nova", nullable=False)
    assistant_persona: Mapped[str | None] = mapped_column(Text)
    voice_id: Mapped[str | None] = mapped_column(String(120))
    ai_config: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {"greeting_style": "professional", "confirm_before_booking": True},
        nullable=False,
    )

    business: Mapped[Business] = relationship(back_populates="settings")

    _FIELD_DEFAULTS: ClassVar[dict[str, Any]] = {
        "slot_interval_minutes": 30,
        "default_duration_minutes": 90,
        "min_party_size": 1,
        "max_party_size": 12,
        "max_days_ahead": 60,
        "min_notice_minutes": 60,
        "cancellation_cutoff_hours": 2,
        "capacity_per_slot": 6,
        "default_language": "en",
    }

    def __init__(self, **kwargs: Any) -> None:
        if "opening_hours" not in kwargs or not kwargs["opening_hours"]:
            kwargs["opening_hours"] = DEFAULT_OPENING_HOURS_TEMPLATE()
        if "supported_languages" not in kwargs or not kwargs["supported_languages"]:
            kwargs["supported_languages"] = ["en", "fa"]
        if "ai_config" not in kwargs or not kwargs["ai_config"]:
            kwargs["ai_config"] = {"greeting_style": "professional", "confirm_before_booking": True}
        # Column defaults only apply at flush time; fill them eagerly so
        # in-memory instances are usable by policy checks and tools.
        for field, default in self._FIELD_DEFAULTS.items():
            if kwargs.get(field) is None:
                kwargs[field] = default
        super().__init__(**kwargs)


def DEFAULT_OPENING_HOURS_TEMPLATE() -> dict[str, Any]:
    """Mon–Fri 17:00–23:00, Sat 12:00–23:00, Sunday closed (business-local)."""
    return {
        "monday": {"open": "17:00", "close": "23:00", "closed": False},
        "tuesday": {"open": "17:00", "close": "23:00", "closed": False},
        "wednesday": {"open": "17:00", "close": "23:00", "closed": False},
        "thursday": {"open": "17:00", "close": "23:00", "closed": False},
        "friday": {"open": "17:00", "close": "23:30", "closed": False},
        "saturday": {"open": "12:00", "close": "23:30", "closed": False},
        "sunday": {"open": "00:00", "close": "00:00", "closed": True},
    }


class User(Base, IdMixin, TimestampMixin):
    """Admin/staff account. Passwords are PBKDF2 hashed (never stored raw)."""

    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="admin", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[Any | None] = mapped_column(UTCDateTime(), nullable=True)
