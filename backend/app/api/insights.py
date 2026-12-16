"""Dashboard, analytics, business settings and health endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.booking.service import BookingService
from app.core.config import get_settings
from app.schemas.customers import CustomerRead  # noqa: F401 (re-exported for typing)
from app.services.analytics import AnalyticsService
from app.services.business_settings import BusinessSettingsService

router = APIRouter(tags=["insights"])


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    settings = get_settings()
    business = BookingService(db, settings).get_business()
    settings_row = BookingService(db, settings).get_business_settings(business)
    summary = AnalyticsService(db, business, settings_row).dashboard_summary()
    summary["upcoming_reservations"] = [
        {
            "id": row.id,
            "reference": row.reference,
            "party_size": row.party_size,
            "reserved_at": row.reserved_at,
            "status": row.status,
            "customer_name": row.customer.name if row.customer else None,
        }
        for row in summary["upcoming_reservations"]
    ]
    summary["recent_conversations"] = [
        {
            "id": row.id,
            "language": row.language,
            "mode": row.mode,
            "status": row.status,
            "outcome": row.outcome,
            "started_at": row.started_at,
            "message_count": row.message_count,
        }
        for row in summary["recent_conversations"]
    ]

    # AI provider + operating-mode status (real, live data — never hardcoded).
    from app.ai.providers import get_provider_manager
    from app.services.support import SupportService
    from app.services.system_settings import force_offline

    try:
        provider_report = get_provider_manager(settings).status_report(db)
        summary["providers"] = {
            "operating_mode": "offline" if force_offline(db) else provider_report["operating_mode"],
            "active_slot": provider_report["active_slot"],
            "active_provider": provider_report["active_provider"],
            "active_model": provider_report["active_model"],
            "slots": [
                {
                    "slot": slot["slot"],
                    "enabled": slot["enabled"],
                    "has_key": slot["has_stored_key"] or slot["has_env_key"],
                    "masked_key": slot["masked_key"],
                    "health_status": slot["health_status"],
                    "last_error_code": slot["last_error_code"],
                    "last_success_at": slot["last_success_at"],
                }
                for slot in provider_report["slots"]
            ],
        }
    except Exception:  # pragma: no cover — status must never break the dashboard
        summary["providers"] = {"operating_mode": "offline", "active_slot": None, "slots": []}

    summary["support"] = SupportService(db, business).stats()
    return summary


@router.get("/analytics/overview")
def analytics_overview(
    include_requests: bool = True,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    business = BookingService(db, settings).get_business()
    settings_row = BookingService(db, settings).get_business_settings(business)
    service = AnalyticsService(db, business, settings_row)
    overview = service.conversation_overview()
    if include_requests:
        overview["top_requests"] = service.top_requests()
    return overview


@router.get("/business/settings")
def get_business_settings(db: Session = Depends(get_db)):
    settings = get_settings()
    business = BookingService(db, settings).get_business()
    row = BusinessSettingsService(db).get_or_create(business)
    return {
        "business": {
            "id": business.id,
            "name": business.name,
            "industry": business.industry,
            "email": business.email,
            "phone": business.phone,
            "timezone": business.timezone,
            "address": business.address,
        },
        "settings": {
            "opening_hours": row.opening_hours,
            "slot_interval_minutes": row.slot_interval_minutes,
            "default_duration_minutes": row.default_duration_minutes,
            "min_party_size": row.min_party_size,
            "max_party_size": row.max_party_size,
            "max_days_ahead": row.max_days_ahead,
            "min_notice_minutes": row.min_notice_minutes,
            "cancellation_cutoff_hours": row.cancellation_cutoff_hours,
            "capacity_per_slot": row.capacity_per_slot,
            "default_language": row.default_language,
            "supported_languages": row.supported_languages,
            "assistant_name": row.assistant_name,
            "assistant_persona": row.assistant_persona,
            "voice_id": row.voice_id,
            "ai_config": row.ai_config,
        },
    }


@router.patch("/business/settings")
def update_business_settings(
    payload: dict,
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    settings = get_settings()
    business = BookingService(db, settings).get_business()
    row = BusinessSettingsService(db).update(business, payload.get("settings", {}))
    return {
        "ok": True,
        "settings": {
            "opening_hours": row.opening_hours,
            "slot_interval_minutes": row.slot_interval_minutes,
            "default_duration_minutes": row.default_duration_minutes,
            "min_party_size": row.min_party_size,
            "max_party_size": row.max_party_size,
            "max_days_ahead": row.max_days_ahead,
            "min_notice_minutes": row.min_notice_minutes,
            "cancellation_cutoff_hours": row.cancellation_cutoff_hours,
            "capacity_per_slot": row.capacity_per_slot,
            "default_language": row.default_language,
            "supported_languages": row.supported_languages,
            "assistant_name": row.assistant_name,
            "assistant_persona": row.assistant_persona,
            "voice_id": row.voice_id,
            "ai_config": row.ai_config,
        },
    }


@router.get("/business/integrations")
def business_integrations(db: Session = Depends(get_db)):
    """Honest integration status derived from environment configuration."""
    settings = get_settings()
    flags = settings.integration_flags()
    rows = [
        {
            "name": "openai",
            "type": "llm/stt/tts/realtime",
            "configured": flags["openai_llm"],
            "status": "configured" if flags["openai_llm"] else "not_configured",
        },
        {
            "name": "elevenlabs",
            "type": "tts",
            "configured": flags["elevenlabs_tts"],
            "status": "configured" if flags["elevenlabs_tts"] else "not_configured",
        },
        {
            "name": "livekit",
            "type": "realtime",
            "configured": flags["livekit"],
            "status": "configured" if flags["livekit"] else "not_configured",
        },
        {"name": settings.crm_provider_name, "type": "crm", "configured": True, "status": "configured"},
        {
            "name": "redis",
            "type": "infra",
            "configured": flags["redis"],
            "status": "configured" if flags["redis"] else "not_configured",
        },
    ]
    return {"mode": "demo" if settings.demo_mode else "live", "integrations": rows}
