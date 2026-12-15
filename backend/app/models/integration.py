"""Integration registry and activity log models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class Integration(Base, IdMixin, TimestampMixin):
    """External integration status (CRM, STT/TTS, realtime transport).

    ``config`` intentionally holds **metadata only** — API keys and secrets
    live exclusively in environment variables and are never persisted.
    """

    __tablename__ = "integrations"
    __table_args__ = (Index("ix_integrations_business_type", "business_id", "type"),)

    business_id: Mapped[str | None] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)  # openai|elevenlabs|hubspot|...
    type: Mapped[str] = mapped_column(String(30), nullable=False)  # llm|stt|tts|realtime|crm
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="not_configured", nullable=False)
    configured: Mapped[bool] = mapped_column(default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(Text)
    config: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class ActivityLog(Base, IdMixin, TimestampMixin):
    """System-wide activity feed for dashboards and auditing."""

    __tablename__ = "activity_log"
    __table_args__ = (
        Index("ix_activity_business_created", "business_id", "created_at"),
        Index("ix_activity_category", "category"),
    )

    business_id: Mapped[str | None] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    actor_type: Mapped[str] = mapped_column(String(20), default="system", nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(30), nullable=False)  # booking|conversation|crm|system
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    extra: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)
