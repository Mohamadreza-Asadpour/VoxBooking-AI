"""Declarative base, UTC-aware datetime column type, and shared mixins.

Design note on timezones: every timestamp is stored as a *naive UTC* value in
the database and converted to/from timezone-aware UTC ``datetime`` objects at
the application boundary. This keeps ordering and range comparisons correct
and portable across SQLite (dev/tests) and PostgreSQL (production).
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, String, TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.security import new_resource_id


class Base(DeclarativeBase):
    """Shared declarative base for all VoxBooking models."""

    def to_dict(self) -> dict[str, Any]:
        """Plain-dict projection (useful for logging and tool payloads)."""
        return {
            column.key: getattr(self, column.key)
            for column in self.__table__.columns  # type: ignore[attr-defined]
        }


class UTCDateTime(TypeDecorator[datetime]):
    """Transparent UTC storage: naive in the DB, tz-aware in Python."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not accepted; pass tz-aware UTC datetimes")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class IdMixin:
    """UUID (hex) primary key."""

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_resource_id)


class TimestampMixin:
    """created_at / updated_at columns maintained by the database layer."""

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


class StrEnum(str, enum.Enum):
    """String enum whose values serialise cleanly to JSON."""

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value
