"""System settings endpoints — the Settings center's persistence layer.

Settings are typed key/value rows (``system_settings``). Secrets are NEVER
stored here (provider keys live encrypted in ``ai_provider_configurations``).
Whitelist-driven updates; every mutation is audited.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin, require_staff
from app.core.logging import get_logger
from app.models import AuditLog
from app.services.system_settings import (
    BOOL_KEYS,
    DEFAULTS,
    ENUM_KEYS,
    INT_KEYS,
    key_name,
    load,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsUpdate(BaseModel):
    """Category-scoped settings patch, e.g. ``{"updates": {"chatbot": {"enabled": false}}}``."""

    updates: dict[str, dict[str, Any]] = Field(description="mapping of category → {setting name → value}")

    @field_validator("updates")
    @classmethod
    def _validate(cls, value: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        known_categories = {category for category, _ in DEFAULTS}
        for category, fields in value.items():
            if category not in known_categories:
                raise ValueError(f"unknown settings category: {category}")
            for name, setting_value in fields.items():
                full = key_name(category, name)
                if (category, name) not in DEFAULTS:
                    raise ValueError(f"unknown setting: {full}")
                if full in BOOL_KEYS and not isinstance(setting_value, bool):
                    raise ValueError(f"{full} must be true/false")
                if full in INT_KEYS and (
                    not isinstance(setting_value, int) or setting_value < 1 or setting_value > 3650
                ):
                    raise ValueError(f"{full} must be an integer between 1 and 3650")
                if full in ENUM_KEYS and setting_value not in ENUM_KEYS[full]:
                    raise ValueError(f"{full} must be one of {ENUM_KEYS[full]}")
        return value


@router.get("")
def get_settings_center(
    db: Session = Depends(get_db),
    _: dict = Depends(require_staff),
) -> dict[str, Any]:
    return {"ok": True, "settings": load(db)}


@router.put("")
def update_settings_center(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> dict[str, Any]:
    from app.models import SystemSetting

    changed: list[str] = []
    for category, fields in payload.updates.items():
        for name, value in fields.items():
            row = (
                db.query(SystemSetting)
                .filter(SystemSetting.category == category, SystemSetting.key == name)
                .first()
            )
            if row is None:
                row = SystemSetting(key=name, category=category, value=value)
                db.add(row)
            else:
                row.value = value
            changed.append(key_name(category, name))
    db.commit()
    db.add(AuditLog(
        actor_type=str(admin.get("role", "admin")),
        action="settings.updated",
        resource_type="system_settings",
        detail={"keys": changed},
    ))
    db.commit()
    logger.info("settings updated: %s", ", ".join(changed))
    return {"ok": True, "settings": load(db), "changed": changed}


@router.get("/audit")
def recent_audit(
    limit: int = 50,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> dict[str, Any]:
    limit = max(1, min(limit, 200))
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "ok": True,
        "events": [
            {
                "id": row.id,
                "actor_type": row.actor_type,
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "outcome": row.outcome,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
    }


__all__ = ["router"]
