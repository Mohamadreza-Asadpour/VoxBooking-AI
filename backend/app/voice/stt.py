"""Speech-to-Text provider interface and OpenAI implementation.

Providers are resolved lazily; with no credentials the platform reports
``configured=False`` honestly instead of fabricating transcripts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT = 60.0


@dataclass
class Transcript:
    """Normalised transcription result."""

    text: str
    language: str | None = None
    duration_seconds: float | None = None
    segments: list[dict[str, Any]] = field(default_factory=list)
    provider: str = "unknown"


class STTError(RuntimeError):
    """Raised when a transcription provider fails."""


class ProviderNotConfiguredError(STTError):
    """Raised when credentials for the provider are missing."""


class STTProvider(Protocol):
    name: str
    configured: bool

    def transcribe(
        self,
        audio: bytes,
        *,
        audio_format: str = "wav",
        language: str | None = None,
        prompt: str | None = None,
    ) -> Transcript: ...


class OpenAISTTProvider:
    """OpenAI transcription (whisper-1 / gpt-4o-mini-transcribe)."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str = "whisper-1",
        base_url: str = "https://api.openai.com/v1",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.configured = bool(api_key)

    def transcribe(
        self,
        audio: bytes,
        *,
        audio_format: str = "wav",
        language: str | None = None,
        prompt: str | None = None,
    ) -> Transcript:
        if not self.configured:
            raise ProviderNotConfiguredError("OpenAI STT requires VOXBOOKING_OPENAI_API_KEY")
        data: dict[str, Any] = {
            "model": (None, self.model),
            "response_format": (None, "verbose_json"),
        }
        if language:
            data["language"] = (None, _bcp47_short(language))
        if prompt:
            data["prompt"] = (None, prompt)
        files = {"file": (f"audio.{audio_format}", audio, f"audio/{audio_format}")}
        try:
            response = httpx.post(
                f"{self.base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                data=data,
                files=files,
                timeout=DEFAULT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise STTError(f"transcription request failed: {exc}") from exc
        if response.status_code >= 400:
            raise STTError(f"transcription failed: HTTP {response.status_code}")
        payload = json.loads(response.text)
        return Transcript(
            text=payload.get("text", "").strip(),
            language=_expand_language(payload.get("language")),
            duration_seconds=payload.get("duration"),
            segments=payload.get("segments") or [],
            provider=self.name,
        )


class GroqSTTProvider:
    """Groq transcription (whisper-large-v3 / whisper-large-v3-turbo).

    Persian is well supported by whisper-large-v3 — this is the recommended
    Persian STT when a Groq key is configured. Groq is OpenAI-compatible, so
    the request shape matches the OpenAI audio API.
    """

    name = "groq"

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str = "whisper-large-v3",
        base_url: str = "https://api.groq.com/openai/v1",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.configured = bool(api_key)

    def transcribe(
        self,
        audio: bytes,
        *,
        audio_format: str = "wav",
        language: str | None = None,
        prompt: str | None = None,
    ) -> Transcript:
        if not self.configured:
            raise ProviderNotConfiguredError("Groq STT requires a Groq API key (env or Settings → AI Providers)")
        data: dict[str, Any] = {
            "model": (None, self.model),
            "response_format": (None, "verbose_json"),
        }
        if language:
            data["language"] = (None, _bcp47_short(language))
        if prompt:
            data["prompt"] = (None, prompt)
        files = {"file": (f"audio.{audio_format}", audio, f"audio/{audio_format}")}
        try:
            response = httpx.post(
                f"{self.base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                data=data,
                files=files,
                timeout=DEFAULT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise STTError(f"transcription request failed: {exc}") from exc
        if response.status_code >= 400:
            raise STTError(f"transcription failed: HTTP {response.status_code}")
        payload = json.loads(response.text)
        return Transcript(
            text=payload.get("text", "").strip(),
            language=_expand_language(payload.get("language")),
            duration_seconds=payload.get("duration"),
            segments=payload.get("segments") or [],
            provider=self.name,
        )


def _bcp47_short(language: str) -> str:
    """Map locale codes ('en-US', 'fa-IR') to STT-friendly short codes."""
    return language.split("-", 1)[0].lower()


def _expand_language(code: str | None) -> str | None:
    if not code:
        return None
    mapping = {"en": "en", "fa": "fa", "persian": "fa", "english": "en"}
    return mapping.get(code.lower(), code.lower()[:2])


def get_stt_provider(settings: Settings | None = None) -> OpenAISTTProvider | GroqSTTProvider:
    """Priority chain: Groq (best Persian support) → OpenAI → honest None.

    Database-stored provider slots are resolved separately via
    ``resolve_stt_for_request`` so Settings-configured keys work too.
    """
    settings = settings or get_settings()
    if settings.groq_api_key:
        return GroqSTTProvider(
            settings.groq_api_key,
            model=settings.groq_stt_model,
            base_url=settings.groq_base_url,
        )
    return OpenAISTTProvider(
        settings.openai_api_key,
        model="whisper-1",
        base_url=settings.openai_base_url,
    )


def resolve_stt_for_request(db: Any, settings: Settings | None = None):
    """STT provider honouring encrypted provider slots (Settings → AI Providers).

    Returns ``(provider, source)`` where source is ``"slot:<name>"`` or
    ``"env"``; ``provider`` is None when nothing is configured.
    """
    from app.ai.providers import get_provider_manager

    settings = settings or get_settings()
    manager = get_provider_manager(settings)
    try:
        slots = manager.usable_slots(db)
    except Exception:
        slots = []
    for slot in slots:
        api_key = manager.resolve_key(db, slot)
        if api_key:
            return (
                GroqSTTProvider(
                    api_key, model=settings.groq_stt_model, base_url=slot.base_url or settings.groq_base_url
                ),
                f"slot:{slot.slot}",
            )
    provider = get_stt_provider(settings)
    if provider.configured:
        return provider, "env"
    return None, "none"


__all__ = [
    "GroqSTTProvider",
    "OpenAISTTProvider",
    "ProviderNotConfiguredError",
    "STTError",
    "STTProvider",
    "Transcript",
    "get_stt_provider",
    "resolve_stt_for_request",
]
