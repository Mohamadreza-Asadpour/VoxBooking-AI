"""AI provider slot configuration — credentials stored encrypted, never plaintext."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, IdMixin, TimestampMixin, UTCDateTime


class ProviderSlot:
    """Priority-ordered credential slots (failover tries them in order)."""

    PRIMARY = "primary"
    SECONDARY = "secondary"
    TERTIARY = "tertiary"

    ALL: tuple[str, ...] = (PRIMARY, SECONDARY, TERTIARY)
    ORDER: tuple[str, ...] = (PRIMARY, SECONDARY, TERTIARY)


class ProviderHealth:
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILING = "failing"
    DISABLED = "disabled"
    COOLDOWN = "cooldown"

    ALL: tuple[str, ...] = (UNKNOWN, HEALTHY, DEGRADED, FAILING, DISABLED, COOLDOWN)


class AIProviderConfiguration(Base, IdMixin, TimestampMixin):
    """One credential slot for a conversational-AI provider (e.g. Groq).

    Security invariants:
    * ``encrypted_api_key`` always stores ``enc:v1:...`` Fernet ciphertext —
      the plaintext key exists only in the request that created it and in
      memory while a call is in flight.
    * ``masked_preview`` (``••••a1b2``) is the only key-derived data returned
      by APIs and shown in the UI.
    """

    __tablename__ = "ai_provider_configurations"
    __table_args__ = (
        Index("ix_ai_provider_config_slot", "slot"),
        UniqueConstraint("slot", name="uq_ai_provider_slot"),
    )

    slot: Mapped[str] = mapped_column(String(16), nullable=False)  # primary|secondary|tertiary
    provider: Mapped[str] = mapped_column(String(40), default="groq", nullable=False)
    label: Mapped[str | None] = mapped_column(String(80))
    encrypted_api_key: Mapped[str | None] = mapped_column(Text)
    masked_preview: Mapped[str | None] = mapped_column(String(40))
    key_fingerprint: Mapped[str | None] = mapped_column(String(64))  # sha256[:16], detects duplicates
    model: Mapped[str] = mapped_column(String(80), default="llama-3.3-70b-versatile", nullable=False)
    base_url: Mapped[str] = mapped_column(String(200), default="https://api.groq.com/openai/v1", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Health bookkeeping (no secrets here — only codes and timestamps)
    health_status: Mapped[str] = mapped_column(String(20), default=ProviderHealth.UNKNOWN, nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error_code: Mapped[str | None] = mapped_column(String(60))
    last_error_message: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(default=0, nullable=False)
    cooldown_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    total_requests: Mapped[int] = mapped_column(default=0, nullable=False)
    total_failures: Mapped[int] = mapped_column(default=0, nullable=False)
    config: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    def is_usable(self, *, now: datetime) -> bool:
        """Enabled, has a stored key, and not cooling down after repeated failures."""
        if not self.enabled or not self.encrypted_api_key:
            return False
        return not (self.cooldown_until is not None and self.cooldown_until > now)


__all__ = ["AIProviderConfiguration", "ProviderHealth", "ProviderSlot"]
