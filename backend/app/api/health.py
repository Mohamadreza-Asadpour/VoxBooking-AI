"""Health and readiness endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.database.session import get_manager
from app.voice.engine import get_engine

router = APIRouter(tags=["ops"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    settings = get_settings()
    engine = get_engine()
    manager = get_manager()
    return {
        "status": "ok" if manager.healthcheck() else "degraded",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "ok" if manager.healthcheck() else "error",
        "mode": "demo" if settings.demo_mode else "live",
        "voice": engine.health_flags(),
    }


__all__ = ["router"]
