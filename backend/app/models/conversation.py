"""Conversation and voice session models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class ConversationStatus:
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"
    FAILED = "failed"


class ConversationOutcome:
    BOOKING_CREATED = "booking_created"
    BOOKING_MODIFIED = "booking_modified"
    BOOKING_CANCELLED = "booking_cancelled"
    INFORMATION = "information"
    UNRESOLVED = "unresolved"


class Conversation(Base, IdMixin, TimestampMixin):
    """One voice/text conversation between a customer and the AI assistant."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_business_started", "business_id", "started_at"),
        Index("ix_conversations_session", "session_id", unique=True),
    )

    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    business_id: Mapped[str] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), index=True)
    channel: Mapped[str] = mapped_column(String(20), default="web", nullable=False)  # web|api|livekit
    mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)  # demo|live
    provider: Mapped[str] = mapped_column(String(40), default="builtin", nullable=False)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ConversationStatus.ACTIVE, nullable=False)
    outcome: Mapped[str | None] = mapped_column(String(40))
    booking_reference: Mapped[str | None] = mapped_column(String(12), index=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    duration_seconds: Mapped[int | None] = mapped_column()
    message_count: Mapped[int] = mapped_column(default=0, nullable=False)
    meta: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)

    customer: Mapped[Customer | None] = relationship(back_populates="conversation_links")
    messages: Mapped[list[ConversationMessage]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ConversationMessage.created_at",
    )


class ConversationMessage(Base, IdMixin, TimestampMixin):
    """A single turn within a conversation (user / assistant / tool / system)."""

    __tablename__ = "conversation_messages"
    __table_args__ = (Index("ix_conversation_messages_conversation", "conversation_id"),)

    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user|assistant|tool|system
    content: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8))
    tool_name: Mapped[str | None] = mapped_column(String(60))
    tool_arguments: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    tool_result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    latency_ms: Mapped[int | None] = mapped_column()
    sequence: Mapped[int] = mapped_column(default=0, nullable=False)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class VoiceSession(Base, IdMixin, TimestampMixin):
    """A voice transport session (WebSocket, LiveKit room, or demo session)."""

    __tablename__ = "voice_sessions"

    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"), index=True)
    mode: Mapped[str] = mapped_column(String(20), default="demo", nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="builtin", nullable=False)
    stt_provider: Mapped[str | None] = mapped_column(String(40))
    tts_provider: Mapped[str | None] = mapped_column(String(40))
    vad_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    locale: Mapped[str] = mapped_column(String(8), default="en-US", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="created", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
