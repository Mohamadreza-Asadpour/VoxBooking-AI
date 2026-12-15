"""Structured logging with secret redaction.

Sensitive values (API keys, tokens) must never reach log output. A dedicated
logging filter scrubs any configured secret string from every record, and a
``redact_mapping`` helper masks credentials that must be logged for debugging.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

from app.core.config import Settings

_SECRET_FILTER_KEY = "_voxbooking_secret_filter"

REDACTED = "***REDACTED***"


class SecretRedactionFilter(logging.Filter):
    """Scrubs known secret values from every log record message."""

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        self._secrets = [secret for secret in secrets if secret and len(secret) >= 6]

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for secret in self._secrets:
            if secret in message:
                message = message.replace(secret, REDACTED)
        record.msg = message
        record.args = None
        return True


class StackTraceSafeFormatter(logging.Formatter):
    """Formatter that keeps stack traces out of user-facing deployments."""

    def __init__(self, include_traceback: bool = False) -> None:
        super().__init__(
            fmt="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        self._include_traceback = include_traceback

    def format(self, record: logging.LogRecord) -> str:
        if not self._include_traceback:
            record.exc_info = None
        return super().format(record)


def configure_logging(settings: Settings) -> None:
    """Idempotent root logger configuration with secret redaction."""
    root = logging.getLogger()
    if getattr(root, _SECRET_FILTER_KEY, False):
        return

    secrets = [
        settings.openai_api_key,
        settings.elevenlabs_api_key,
        settings.livekit_api_secret,
        settings.admin_api_token,
        settings.hubspot_api_token,
    ]
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StackTraceSafeFormatter(include_traceback=settings.debug))
    handler.addFilter(SecretRedactionFilter(secrets))
    root.handlers = [handler]
    root.setLevel(logging.DEBUG if settings.debug else logging.INFO)
    setattr(root, _SECRET_FILTER_KEY, True)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def redact_mapping(values: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``values`` safe for logging (masks credential-ish keys)."""
    sensitive_keys = {"api_key", "token", "secret", "password", "authorization", "credential"}
    cleaned: dict[str, Any] = {}
    for key, value in values.items():
        if any(marker in key.lower() for marker in sensitive_keys):
            cleaned[key] = REDACTED if value else value
        else:
            cleaned[key] = value
    return cleaned
