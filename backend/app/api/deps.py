"""Shared FastAPI dependencies: DB session and admin authentication.

Admin authentication model (documented in README):
* When ``VOXBOOKING_ADMIN_API_TOKEN`` is set, mutating admin endpoints require
  ``Authorization: Bearer <token>`` (or ``X-Admin-Token``).
* Without a token, dev/test environments allow anonymous admin access so the
  frontend can run against a local backend out of the box; production refuses
  to boot without a token (see ``Settings.validate_production_safety``).
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import AuthenticationError, constant_time_equals
from app.database.session import get_db


def get_app_settings() -> Settings:
    return get_settings()


def require_admin(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    if settings.admin_api_token:
        token: str | None = None
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        token = token or x_admin_token
        if not constant_time_equals(token, settings.admin_api_token):
            raise AuthenticationError("invalid or missing admin token")
        return {"role": "admin", "auth": "token"}
    if settings.is_production:  # pragma: no cover - startup guard already blocks this
        raise AuthenticationError("admin token required in production")
    return {"role": "admin", "auth": "anonymous-dev"}


def require_staff(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Admin **or** support-agent token (support dashboard endpoints)."""
    if settings.admin_api_token or settings.agent_api_token:
        token: str | None = None
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        token = token or x_admin_token
        if settings.admin_api_token and constant_time_equals(token, settings.admin_api_token):
            return {"role": "admin", "auth": "token"}
        if settings.agent_api_token and constant_time_equals(token, settings.agent_api_token):
            return {"role": "agent", "auth": "token"}
        raise AuthenticationError("invalid or missing staff token")
    if settings.is_production:  # pragma: no cover - startup guard blocks this
        raise AuthenticationError("staff token required in production")
    return {"role": "admin", "auth": "anonymous-dev"}


def get_app_settings() -> Settings:
    return get_settings()


__all__ = ["Depends", "Session", "get_app_settings", "get_db", "require_admin", "require_staff"]
