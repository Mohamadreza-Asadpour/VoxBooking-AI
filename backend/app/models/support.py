"""Support ticket models: customer requests escalated to human agents."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class TicketStatus:
    NEW = "new"
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    WAITING_CUSTOMER = "waiting_customer"
    RESOLVED = "resolved"
    CLOSED = "closed"

    ALL: tuple[str, ...] = (NEW, OPEN, IN_PROGRESS, WAITING_CUSTOMER, RESOLVED, CLOSED)
    OPEN_STATUSES: tuple[str, ...] = (NEW, OPEN, IN_PROGRESS, WAITING_CUSTOMER)


class TicketPriority:
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"

    ALL: tuple[str, ...] = (LOW, NORMAL, HIGH, URGENT)


class TicketCategory:
    BOOKING = "booking"
    QUESTION = "question"
    COMPLAINT = "complaint"
    FEEDBACK = "feedback"
    OTHER = "other"

    ALL: tuple[str, ...] = (BOOKING, QUESTION, COMPLAINT, FEEDBACK, OTHER)


class MessageAuthor:
    CUSTOMER = "customer"
    AGENT = "agent"
    AI = "ai"
    SYSTEM = "system"


class SupportTicket(Base, IdMixin, TimestampMixin):
    """A human-handoff request created by the assistant or the customer."""

    __tablename__ = "support_tickets"
    __table_args__ = (
        Index("ix_support_tickets_business_status", "business_id", "status"),
        Index("ix_support_tickets_business_priority", "business_id", "priority"),
        Index("ix_support_tickets_business_created", "business_id", "created_at"),
        Index("ix_support_tickets_assigned", "assigned_agent_id"),
        UniqueConstraint("tracking_code", name="uq_support_tickets_tracking"),
    )

    tracking_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default=TicketStatus.NEW, nullable=False)
    priority: Mapped[str] = mapped_column(String(12), default=TicketPriority.NORMAL, nullable=False)
    category: Mapped[str] = mapped_column(String(24), default=TicketCategory.OTHER, nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    assigned_agent_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    first_responded_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_via: Mapped[str] = mapped_column(String(20), default="chat", nullable=False)  # chat|voice|api|offline
    meta: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)

    customer = relationship("Customer", backref="support_tickets")
    agent = relationship("User")
    messages: Mapped[list[SupportMessage]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SupportMessage.created_at",
    )


class SupportMessage(Base, IdMixin, TimestampMixin):
    """One message inside a ticket thread (public reply or internal note)."""

    __tablename__ = "support_messages"
    __table_args__ = (Index("ix_support_messages_ticket", "ticket_id"),)

    ticket_id: Mapped[str] = mapped_column(ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False)
    author_type: Mapped[str] = mapped_column(String(12), nullable=False)  # customer|agent|ai|system
    author_id: Mapped[str | None] = mapped_column(String(64))
    author_name: Mapped[str | None] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal_note: Mapped[bool] = mapped_column(default=False, nullable=False)

    ticket: Mapped[SupportTicket] = relationship(back_populates="messages")


__all__ = [
    "MessageAuthor",
    "SupportMessage",
    "SupportTicket",
    "TicketCategory",
    "TicketPriority",
    "TicketStatus",
]
