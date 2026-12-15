"""Customer CRM models: profiles, notes, and interaction history."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class Customer(Base, IdMixin, TimestampMixin):
    """A CRM contact. Uniqueness is scoped per business by email/phone."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_business_name", "business_id", "name"),
        Index("ix_customers_business_phone", "business_id", "phone"),
        Index("ix_customers_business_email", "business_id", "email"),
    )

    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    preferred_language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    vip: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    crm_external_id: Mapped[str | None] = mapped_column(String(120))
    crm_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_interaction_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    business: Mapped[Business] = relationship(back_populates="customers")
    reservations: Mapped[list[Reservation]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", passive_deletes=True
    )
    conversation_links: Mapped[list[Conversation]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", passive_deletes=True
    )
    notes_history: Mapped[list[CustomerNote]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", passive_deletes=True
    )


class CustomerNote(Base, IdMixin, TimestampMixin):
    """Free-form CRM note left by staff or the AI agent."""

    __tablename__ = "customer_notes"

    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    author: Mapped[str] = mapped_column(String(20), default="admin", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    customer: Mapped[Customer] = relationship(back_populates="notes_history")
