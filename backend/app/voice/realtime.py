"""Real-time transport providers (OpenAI Realtime API).

Architecture note (docs/voice-ai.md): in Live Voice Mode the browser opens a
WebSocket directly to the OpenAI Realtime endpoint using a short-lived
*ephemeral session token* minted here — audio never transits this backend, so
latency stays low and no raw audio is stored. Function calls flow through the
Realtime tool bridge into the same BookingToolRegistry used by demo mode.
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT = 30.0


class RealtimeError(RuntimeError):
    """Raised when a realtime provider fails."""


class ProviderNotConfiguredError(RealtimeError):
    """Raised when realtime credentials are missing."""


class RealtimeProvider(Protocol):
    name: str
    configured: bool

    def create_session_token(self, *, instructions: str, voice: str | None = None) -> dict: ...


class OpenAIRealtimeProvider:
    """Mints ephemeral browser session tokens for the OpenAI Realtime API."""

    name = "openai_realtime"

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str = "gpt-4o-realtime-preview",
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.configured = bool(api_key)

    def create_session_token(self, *, instructions: str, voice: str | None = None) -> dict[str, Any]:
        if not self.configured:
            raise ProviderNotConfiguredError("OpenAI Realtime requires VOXBOOKING_OPENAI_API_KEY")
        payload: dict[str, Any] = {
            "model": self.model,
            "instructions": instructions,
            "voice": voice or "shimmer",
            "input_audio_format": "pcm16",
            "output_audio_format": "pcm16",
            "turn_detection": {"type": "server_vad"},
            "modalities": ["text", "audio"],
        }
        try:
            response = httpx.post(
                f"{self.base_url}/realtime/sessions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=DEFAULT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise RealtimeError(f"realtime session request failed: {exc}") from exc
        if response.status_code >= 400:
            raise RealtimeError(f"realtime session failed: HTTP {response.status_code}")
        body = response.json()
        return {
            "client_secret": body.get("client_secret", {}).get("value"),
            "url": f"wss://api.openai.com/v1/realtime?model={self.model}",
            "model": self.model,
            "expires_at": body.get("client_secret", {}).get("expires_at"),
        }


def get_realtime_provider(settings: Settings | None = None) -> OpenAIRealtimeProvider:
    settings = settings or get_settings()
    return OpenAIRealtimeProvider(
        settings.openai_api_key,
        model=settings.openai_realtime_model,
        base_url=settings.openai_base_url,
    )


__all__ = [
    "OpenAIRealtimeProvider",
    "ProviderNotConfiguredError",
    "RealtimeError",
    "RealtimeProvider",
    "get_realtime_provider",
]
