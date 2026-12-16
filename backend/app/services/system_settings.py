"""Typed accessors + defaults for the ``system_settings`` store (Settings center).

Single source of truth for setting keys, types and defaults; the API layer
imports from here.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import SystemSetting

DEFAULTS: dict[tuple[str, str], Any] = {
    ("chatbot", "enabled"): True,
    ("chatbot", "require_registration"): True,
    ("chatbot", "welcome_message"): "",
    ("chatbot", "language"): "en",
    ("chatbot", "support_available"): True,
    ("offline", "force_offline"): False,
    ("offline", "show_status_badge"): True,
    ("security", "conversation_retention_days"): 180,
    ("security", "audit_log_enabled"): True,
}
BOOL_KEYS = {
    "chatbot.enabled",
    "chatbot.require_registration",
    "chatbot.support_available",
    "offline.force_offline",
    "offline.show_status_badge",
    "security.audit_log_enabled",
}
INT_KEYS = {"security.conversation_retention_days"}
ENUM_KEYS = {"chatbot.language": ("en", "fa")}


def key_name(category: str, name: str) -> str:
    return f"{category}.{name}"


def get_bool(db: Session, category: str, name: str, default: bool) -> bool:
    row = (
        db.query(SystemSetting)
        .filter(SystemSetting.category == category, SystemSetting.key == name)
        .first()
    )
    if row is None:
        return default
    return bool(row.value)


def force_offline(db: Session) -> bool:
    """True when an admin pinned the platform into offline mode."""
    return get_bool(db, "offline", "force_offline", False)


def load(db: Session) -> dict[str, dict[str, Any]]:
    rows = {
        (row.category, row.key): row.value
        for row in db.query(SystemSetting).all()
    }
    grouped: dict[str, dict[str, Any]] = {}
    for (category, name), default in DEFAULTS.items():
        grouped.setdefault(category, {})[name] = rows.get((category, name), default)
    return grouped


__all__ = ["BOOL_KEYS", "DEFAULTS", "ENUM_KEYS", "INT_KEYS", "force_offline", "get_bool", "key_name", "load"]
