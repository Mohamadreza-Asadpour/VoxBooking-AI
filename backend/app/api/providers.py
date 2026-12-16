"""AI provider management endpoints (admin only).

Security: key material is accepted once in a POST body, encrypted at rest,
and never returned — responses carry masked previews and health metadata
only. All mutations write an AuditLog entry.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.providers import get_provider_manager
from app.api.deps import get_app_settings, get_db, require_admin
from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import NotFoundError, ValidationError
from app.models import ProviderSlot

logger = get_logger(__name__)

router = APIRouter(prefix="/providers", tags=["providers"])


class SetKeyRequest(BaseModel):
    api_key: str = Field(min_length=8, max_length=400)
    model: str | None = Field(default=None, max_length=80)
    base_url: str | None = Field(default=None, max_length=200)
    label: str | None = Field(default=None, max_length=80)
    enabled: bool | None = None


class UpdateSlotRequest(BaseModel):
    enabled: bool | None = None
    model: str | None = Field(default=None, max_length=80)


class TestConnectionRequest(BaseModel):
    slot: str = Field(pattern="^(primary|secondary|tertiary)$")
    api_key: str | None = Field(default=None, max_length=400)


@router.get("/status")
def provider_status(
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> dict[str, Any]:
    return get_provider_manager().status_report(db)


@router.put("/keys/{slot}")
def set_provider_key(
    slot: str,
    payload: SetKeyRequest,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    if slot not in ProviderSlot.ALL:
        raise NotFoundError(f"unknown provider slot: {slot}", code="unknown_slot")
    manager = get_provider_manager(settings)
    try:
        row = manager.set_key(
            db,
            slot,
            payload.api_key,
            model=payload.model,
            base_url=payload.base_url,
            label=payload.label,
            enabled=payload.enabled,
            actor=str(admin.get("role", "admin")),
        )
    except ValueError as exc:
        raise ValidationError(str(exc), code="invalid_provider_key") from exc
    logger.info("provider key stored slot=%s actor=%s", slot, admin.get("role"))
    return {"ok": True, "slot": row.slot, "masked_key": row.masked_preview,
            "message": f"Key stored (encrypted) for the {slot} slot."}


@router.patch("/keys/{slot}")
def update_provider_slot(
    slot: str,
    payload: UpdateSlotRequest,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> dict[str, Any]:
    if slot not in ProviderSlot.ALL:
        raise NotFoundError(f"unknown provider slot: {slot}", code="unknown_slot")
    manager = get_provider_manager()
    if payload.enabled is not None:
        manager.set_enabled(db, slot, payload.enabled)
    if payload.model:
        manager.update_model(db, slot, payload.model)
    return {"ok": True, "slot": slot, "message": "Slot updated."}


@router.delete("/keys/{slot}")
def delete_provider_key(
    slot: str,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> dict[str, Any]:
    if slot not in ProviderSlot.ALL:
        raise NotFoundError(f"unknown provider slot: {slot}", code="unknown_slot")
    removed = get_provider_manager().clear_key(db, slot)
    if not removed:
        return {"ok": True, "slot": slot, "message": "No stored key existed for this slot."}
    return {"ok": True, "slot": slot, "message": f"Key removed from the {slot} slot."}


@router.post("/test")
def test_provider_connection(
    payload: TestConnectionRequest,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
) -> dict[str, Any]:
    """Live probe. An ``api_key`` in the body tests a *new* key before saving."""
    result = get_provider_manager().test_connection(db, payload.slot, api_key=payload.api_key)
    return result


__all__ = ["router"]
