"""Reservation and reservation history models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class ReservationStatus:
    """String constants (kept as plain strings for JSON friendliness)."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    SEATED = "seated"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"

    ALL: tuple[str, ...] = (
        PENDING,
        CONFIRMED,
        SEATED,
        COMPLETED,
        CANCELLED,
        NO_SHOW,
    )
    ACTIVE: tuple[str, ...] = (PENDING, CONFIRMED, SEATED)


class ReservationSource:
    VOICE_AI = "voice_ai"
    MANUAL = "manual"
    API = "api"
    DEMO_SEED = "demo_seed"

    ALL: tuple[str, ...] = (VOICE_AI, MANUAL, API, DEMO_SEED)


class Reservation(Base, IdMixin, TimestampMixin):
    """A table/booking reservation with timezone-aware scheduling."""

    __tablename__ = "reservations"
    __table_args__ = (
        Index("ix_reservations_business_time", "business_id", "reserved_at"),
        Index("ix_reservations_business_status", "business_id", "status"),
        Index("ix_reservations_customer", "customer_id"),
    )

    reference: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    party_size: Mapped[int] = mapped_column(nullable=False)
    reserved_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(default=90, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ReservationStatus.PENDING, nullable=False)
    source: Mapped[str] = mapped_column(String(20), default=ReservationSource.API, nullable=False)
    occasion: Mapped[str | None] = mapped_column(String(80))
    special_requests: Mapped[str | None] = mapped_column(Text)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)

    business: Mapped[Business] = relationship(back_populates="reservations")
    customer: Mapped[Customer] = relationship(back_populates="reservations")
    history: Mapped[list[ReservationHistoryEntry]] = relationship(
        back_populates="reservation", cascade="all, delete-orphan", passive_deletes=True
    )


class ReservationHistoryEntry(Base, IdMixin, TimestampMixin):
    """Audit trail entry for every reservation mutation."""

    __tablename__ = "reservation_history"
    __table_args__ = (Index("ix_reservation_history_reservation", "reservation_id"),)

    reservation_id: Mapped[str] = mapped_column(ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False)
    actor: Mapped[str] = mapped_column(String(20), nullable=False)  # ai | admin | system | api
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    reservation: Mapped[Reservation] = relationship(back_populates="history")
