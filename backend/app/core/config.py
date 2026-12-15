"""Application configuration.

All settings come from environment variables prefixed with ``VOXBOOKING_``
(or an optional ``.env`` file). The application is designed to boot with *no*
credentials configured — external providers are detected lazily and the
platform degrades to honest Demo Mode instead of pretending to be live.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


def _parse_csv(value: object) -> object:
    """Allow comma separated env values for list fields."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    """Strongly typed application settings (PEP 8, pydantic-settings v2)."""

    model_config = SettingsConfigDict(
        env_prefix="VOXBOOKING_",
        env_file=(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------- runtime --
    app_name: str = "VoxBooking AI"
    app_version: str = "1.0.0"
    environment: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    api_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./voxbooking.db"
    cors_origins: list[str] = Field(default_factory=list)

    # ------------------------------------------------------------ security --
    admin_api_token: str | None = None
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 120
    redis_url: str | None = None
    websocket_max_message_bytes: int = 1_000_000

    # ------------------------------------------------------------- business -
    business_name: str = "VoxBooking AI Demo Restaurant"
    business_timezone: str = "UTC"

    # ---------------------------------------------------------- ai / voice --
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_realtime_model: str = "gpt-4o-realtime-preview"
    openai_base_url: str = "https://api.openai.com/v1"

    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id: str | None = None
    elevenlabs_model_id: str = "eleven_turbo_v2_5"

    livekit_url: str | None = None
    livekit_api_key: str | None = None
    livekit_api_secret: str | None = None

    # ------------------------------------------------------------------ crm -
    hubspot_api_token: str | None = None
    crm_sync_max_attempts: int = 5
    crm_sync_backoff_seconds: float = 2.0

    # ------------------------------------------------------------------ i18n -
    default_language: str = "en"
    supported_languages: list[str] = Field(default_factory=lambda: ["en", "fa"])

    @field_validator("cors_origins", "supported_languages", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        return _parse_csv(value)

    # ----------------------------------------------------- derived helpers --
    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def demo_mode(self) -> bool:
        """True when no conversational AI provider is configured.

        Demo Mode is an *honest* state: booking, CRM and analytics run on the
        real backend, but the assistant brain is the deterministic built-in
        orchestrator instead of an external LLM, and no TTS/STT audio flows.
        """
        return not self.openai_api_key

    @property
    def live_voice_available(self) -> bool:
        return bool(self.openai_api_key or (self.livekit_url and self.livekit_api_key))

    @property
    def tts_provider_name(self) -> str | None:
        if self.elevenlabs_api_key:
            return "elevenlabs"
        if self.openai_api_key:
            return "openai"
        return None

    @property
    def stt_provider_name(self) -> str | None:
        return "openai" if self.openai_api_key else None

    @property
    def crm_provider_name(self) -> str:
        return "hubspot" if self.hubspot_api_token else "internal"

    def integration_flags(self) -> dict[str, bool]:
        return {
            "openai_llm": bool(self.openai_api_key),
            "openai_stt": bool(self.openai_api_key),
            "openai_tts": bool(self.openai_api_key),
            "elevenlabs_tts": bool(self.elevenlabs_api_key),
            "openai_realtime": bool(self.openai_api_key),
            "livekit": bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret),
            "hubspot_crm": bool(self.hubspot_api_token),
            "redis": bool(self.redis_url),
        }

    def validate_production_safety(self) -> list[str]:
        """Return a list of fatal misconfigurations for production deploys."""
        errors: list[str] = []
        if self.is_production and not self.admin_api_token:
            errors.append("VOXBOOKING_ADMIN_API_TOKEN must be set when VOXBOOKING_ENVIRONMENT=production")
        if self.is_production and self.debug:
            errors.append("VOXBOOKING_DEBUG must be false in production")
        if self.is_production and self.database_url.startswith("sqlite"):
            errors.append("SQLite is not a supported production database; use PostgreSQL")
        return errors


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor (dependency-friendly)."""
    return Settings()
