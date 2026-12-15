"""OpenAI Chat Completions client (httpx-based, no SDK dependency).

Used by the live orchestrator for function-calling turns. When no API key is
configured the orchestrator layer picks the built-in Demo brain instead —
this client is never called with fabricated credentials.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT = 60.0
SYSTEM_TEMPERATURE = 0.4


class LLMError(RuntimeError):
    """Raised when the LLM provider fails."""


class ProviderNotConfiguredError(LLMError):
    """Raised when no API key is present."""


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass
class AssistantReply:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, int] = field(default_factory=dict)


class OpenAIChatClient:
    """Thin, testable wrapper around the Chat Completions API."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        model: str | None = None,
        base_url: str | None = None,
        settings: Settings | None = None,
    ) -> None:
        settings = settings or get_settings()
        self.api_key = api_key if api_key is not None else settings.openai_api_key
        self.model = model or settings.openai_model
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.configured = bool(self.api_key)

    # ---------------------------------------------------------------- public
    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = SYSTEM_TEMPERATURE,
        max_tokens: int = 700,
    ) -> AssistantReply:
        if not self.configured:
            raise ProviderNotConfiguredError("OpenAI LLM requires VOXBOOKING_OPENAI_API_KEY")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=DEFAULT_TIMEOUT,
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed: {exc}") from exc
        if response.status_code >= 400:
            raise LLMError(f"LLM failed: HTTP {response.status_code}")
        body = response.json()
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message", {})
        tool_calls = []
        for call in message.get("tool_calls") or []:
            try:
                arguments = json.loads(call.get("function", {}).get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            tool_calls.append(ToolCall(name=call.get("function", {}).get("name", ""), arguments=arguments))
        return AssistantReply(
            content=message.get("content"),
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason"),
            usage=body.get("usage", {}) or {},
        )


__all__ = [
    "AssistantReply",
    "LLMError",
    "OpenAIChatClient",
    "ProviderNotConfiguredError",
    "ToolCall",
]
