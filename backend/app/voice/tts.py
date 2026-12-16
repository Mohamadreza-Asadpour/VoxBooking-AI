"""Text-to-Speech provider interface: ElevenLabs and OpenAI implementations.

The resolver returns the first configured provider in priority order
(ElevenLabs → OpenAI) and ``None`` when nothing is configured — callers then
skip audio gracefully rather than faking it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT = 60.0


@dataclass
class SpeechResult:
    audio: bytes
    audio_format: str
    voice_id: str
    provider: str


class TTSError(RuntimeError):
    """Raised when a TTS provider fails."""


class ProviderNotConfiguredError(TTSError):
    """Raised when credentials are missing."""


class TTSProvider(Protocol):
    name: str
    configured: bool

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        language: str | None = None,
        speed: float = 1.0,
    ) -> SpeechResult: ...

    def supports_language(self, language: str | None) -> bool:
        """Honest capability check — callers skip audio instead of faking it."""
        ...


class ElevenLabsTTSProvider:
    """ElevenLabs text-to-speech (supports multilingual v2/turbo models)."""

    name = "elevenlabs"
    DEFAULT_VOICE = "EXAVITQu4vr4xnSDxMaL"  # "Sarah" — pleasant neutral voice
    # eleven_turbo_v2_5 / multilingual_v2 cover Persian; voices are tuned per
    # language at synth time by the model itself.
    SUPPORTED_LANGUAGES: ClassVar[set[str]] = {"en", "fa"}

    def __init__(
        self,
        api_key: str | None,
        *,
        voice_id: str | None = None,
        model_id: str = "eleven_turbo_v2_5",
    ) -> None:
        self.api_key = api_key
        self.voice_id = voice_id or self.DEFAULT_VOICE
        self.model_id = model_id
        self.configured = bool(api_key)

    def supports_language(self, language: str | None) -> bool:
        if not language:
            return True
        return language.split("-", 1)[0].lower() in self.SUPPORTED_LANGUAGES

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        language: str | None = None,
        speed: float = 1.0,
    ) -> SpeechResult:
        if not self.configured:
            raise ProviderNotConfiguredError("ElevenLabs TTS requires VOXBOOKING_ELEVENLABS_API_KEY")
        voice = voice_id or self.voice_id
        payload = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": {"speed": max(0.5, min(speed, 2.0))},
        }
        if language:
            payload["language_code"] = language.split("-", 1)[0]
        try:
            response = httpx.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                headers={"xi-api-key": self.api_key, "Content-Type": "application/json"},
                json=payload,
                params={"output_format": "mp3_44100_128"},
                timeout=DEFAULT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise TTSError(f"elevenlabs request failed: {exc}") from exc
        if response.status_code >= 400:
            raise TTSError(f"elevenlabs failed: HTTP {response.status_code}")
        return SpeechResult(audio=response.content, audio_format="mp3", voice_id=voice, provider=self.name)


class OpenAITTSProvider:
    """OpenAI text-to-speech (tts-1 / gpt-4o-mini-tts)."""

    name = "openai"
    DEFAULT_VOICE = "shimmer"
    SUPPORTED_LANGUAGES: ClassVar[set[str]] = {"en", "fa"}

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str = "gpt-4o-mini-tts",
        voice_id: str | None = None,
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.voice_id = voice_id or self.DEFAULT_VOICE
        self.base_url = base_url.rstrip("/")
        self.configured = bool(api_key)

    def supports_language(self, language: str | None) -> bool:
        if not language:
            return True
        return language.split("-", 1)[0].lower() in self.SUPPORTED_LANGUAGES

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        language: str | None = None,
        speed: float = 1.0,
    ) -> SpeechResult:
        if not self.configured:
            raise ProviderNotConfiguredError("OpenAI TTS requires VOXBOOKING_OPENAI_API_KEY")
        voice = voice_id or self.voice_id
        try:
            response = httpx.post(
                f"{self.base_url}/audio/speech",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "voice": voice,
                    "input": text,
                    "response_format": "mp3",
                    "speed": max(0.25, min(speed, 4.0)),
                },
                timeout=DEFAULT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise TTSError(f"openai tts request failed: {exc}") from exc
        if response.status_code >= 400:
            raise TTSError(f"openai tts failed: HTTP {response.status_code}")
        return SpeechResult(audio=response.content, audio_format="mp3", voice_id=voice, provider=self.name)


def get_tts_provider(settings: Settings | None = None) -> TTSProvider | None:
    """Priority chain: ElevenLabs → OpenAI → None (honest 'not configured')."""
    settings = settings or get_settings()
    if settings.elevenlabs_api_key:
        return ElevenLabsTTSProvider(
            settings.elevenlabs_api_key,
            voice_id=settings.elevenlabs_voice_id,
            model_id=settings.elevenlabs_model_id,
        )
    if settings.openai_api_key:
        return OpenAITTSProvider(settings.openai_api_key, base_url=settings.openai_base_url)
    return None


__all__ = [
    "ElevenLabsTTSProvider",
    "OpenAITTSProvider",
    "ProviderNotConfiguredError",
    "SpeechResult",
    "TTSError",
    "TTSProvider",
    "get_tts_provider",
]
