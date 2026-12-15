"""Pytest fixtures: isolated SQLite databases and app clients per test."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

# Ensure test settings never pick up a developer's .env values — environment
# variables take precedence over dotenv in pydantic-settings.
os_environ_defaults = {
    "VOXBOOKING_ENVIRONMENT": "test",
    "VOXBOOKING_ADMIN_API_TOKEN": "",
    "VOXBOOKING_OPENAI_API_KEY": "",
    "VOXBOOKING_ELEVENLABS_API_KEY": "",
    "VOXBOOKING_REDIS_URL": "",
}

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    """Every test gets its own database URL and no provider credentials."""
    for key, value in os_environ_defaults.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("VOXBOOKING_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def make_settings(tmp_path) -> Settings:
    return Settings(
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        cors_origins=[],
        admin_api_token=None,
        business_name="Test Bistro",
        business_timezone="UTC",
    )


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture()
def db_manager(settings):
    from app.database.session import DatabaseSessionManager, reset_manager

    reset_manager()
    manager = DatabaseSessionManager(settings)
    manager.create_all()
    manager.seed_defaults(settings)
    yield manager
    manager.engine.dispose()
    reset_manager()


@pytest.fixture()
def client():
    """TestClient with a fully isolated database and engine caches."""
    from app.database.session import reset_manager
    from app.main import create_app
    from app.voice.engine import reset_engine

    reset_manager()
    reset_engine()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    reset_manager()
    reset_engine()


# ---------------------------------------------------------------------------
# Time helpers — the default business runs Mon–Fri 17:00–23:00 (+Fri 23:30,
# Sat 12:00–23:30) in UTC, Sunday closed.
# ---------------------------------------------------------------------------
def next_friday_1900() -> datetime:
    """Next Friday 19:00 as aware UTC (business = UTC in tests)."""
    now = datetime.now(timezone.utc)
    days_ahead = (4 - now.weekday()) % 7
    if days_ahead == 0 and now.hour >= 22:
        days_ahead = 7
    day = now + timedelta(days=days_ahead or 7)
    return day.replace(hour=19, minute=0, second=0, microsecond=0)


@pytest.fixture()
def friday_slot() -> datetime:
    return next_friday_1900()
