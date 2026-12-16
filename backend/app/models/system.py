"""Platform-level key/value settings and the security audit log."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, IdMixin, TimestampMixin


class SystemSetting(Base, IdMixin, TimestampMixin):
    """Typed configuration store persisted in the database (not env-only).

    Grouped by ``category`` so the settings UI can render sections; values are
    JSON so lists/objects are supported. Secrets must NEVER be stored here —
    provider keys belong in ``AIProviderConfiguration`` (encrypted).
    """

    __tablename__ = "system_settings"
    __table_args__ = (
        Index("ix_system_settings_category", "category"),
        UniqueConstraint("key", name="uq_system_settings_key"),
    )

    key: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="general", nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    business_id: Mapped[str | None] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )


class AuditLog(Base, IdMixin, TimestampMixin):
    """Security-relevant events: auth, credential changes, setting changes.

    Deliberately separate from the customer-facing ``ActivityLog``. Never
    stores secrets — only actions, actors and safe metadata.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_created", "created_at"),
        Index("ix_audit_log_action", "action"),
        Index("ix_audit_log_resource", "resource_type", "resource_id"),
    )

    actor_type: Mapped[str] = mapped_column(String(20), default="system", nullable=False)  # admin|agent|customer|system
    actor_id: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(40))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(20), default="success", nullable=False)  # success|failure
    detail: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON)
    ip_address: Mapped[str | None] = mapped_column(String(64))


__all__ = ["AuditLog", "SystemSetting"]
