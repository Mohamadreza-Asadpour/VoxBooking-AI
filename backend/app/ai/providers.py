"""AI provider management: three credential slots, failover, health tracking.

Design
------
* Credentials live in ``ai_provider_configurations`` rows, encrypted at rest
  (``app.core.crypto.SecretBox``). Plaintext keys exist only inside the
  request that stored them and in memory while a call runs.
* ``ProviderManager.execute()`` walks slots in priority order
  (primary → secondary → tertiary). A slot is skipped when disabled, empty,
  or cooling down after repeated failures.
* Failures are classified: auth / rate_limit / quota / timeout / network /
  provider errors **trigger failover**; caller-side bad requests (HTTP 400/
  422 with our own payload shapes) do **not** — switching keys cannot fix
  an invalid request.
* Health bookkeeping records timestamps, error codes and exponential
  cooldowns — never key material and never full error bodies (they may
  contain account identifiers).
* ``execute`` reports which slot answered so the app can label responses as
  ``online`` (primary), ``backup`` (secondary/tertiary) or ``offline``
  (all slots failed → deterministic local engine).
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, ClassVar

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.crypto import SecretBox, dev_secret_box, is_encrypted
from app.core.logging import get_logger
from app.core.security import new_resource_id
from app.database.base import utcnow
from app.models import AIProviderConfiguration, AuditLog, ProviderHealth, ProviderSlot

logger = get_logger(__name__)

# Exponential cooldown: 30s → 60s → 120s → … capped at 10 minutes.
COOLDOWN_BASE_SECONDS = 30
COOLDOWN_MAX_SECONDS = 600
PROBE_TIMEOUT = 20.0


class ProviderFailureClass:
    AUTH = "auth"
    RATE_LIMIT = "rate_limit"
    QUOTA = "quota"
    TIMEOUT = "timeout"
    NETWORK = "network"
    PROVIDER = "provider_error"
    BAD_REQUEST = "bad_request"  # our fault; failover pointless
    UNKNOWN = "unknown"

    FAILOVER_CLASSES: ClassVar[set[str]] = {AUTH, RATE_LIMIT, QUOTA, TIMEOUT, NETWORK, PROVIDER, UNKNOWN}


def classify_provider_exception(exc: Exception) -> str:
    """Map an exception to a failure class without exposing secrets."""
    status = getattr(exc, "status_code", None) or getattr(exc, "response_status", None)
    if isinstance(exc, httpx.TimeoutException):
        return ProviderFailureClass.TIMEOUT
    if isinstance(exc, httpx.HTTPError):
        return ProviderFailureClass.NETWORK
    if status is None:
        text = str(exc).lower()
        if "http 401" in text or "http 403" in text or "unauthorized" in text or "invalid api key" in text:
            return ProviderFailureClass.AUTH
        if "http 429" in text:
            return ProviderFailureClass.RATE_LIMIT
        if "http 402" in text or "quota" in text:
            return ProviderFailureClass.QUOTA
        if "timeout" in text:
            return ProviderFailureClass.TIMEOUT
        if "http 400" in text or "http 422" in text:
            return ProviderFailureClass.BAD_REQUEST
        if "http 5" in text:  # any 5xx from the provider
            return ProviderFailureClass.PROVIDER
        return ProviderFailureClass.UNKNOWN
    if status in (401, 403):
        return ProviderFailureClass.AUTH
    if status == 429:
        return ProviderFailureClass.RATE_LIMIT
    if status == 402:
        return ProviderFailureClass.QUOTA
    if status in (400, 422):
        return ProviderFailureClass.BAD_REQUEST
    if status >= 500:
        return ProviderFailureClass.PROVIDER
    return ProviderFailureClass.UNKNOWN


@dataclass
class ProviderOutcome:
    """Result of a failover-aware execution."""

    ok: bool
    value: Any = None
    error: Exception | None = None
    error_class: str | None = None
    slot: str | None = None
    provider: str | None = None
    model: str | None = None
    mode: str = "offline"  # online | backup | offline
    attempts: list[dict[str, Any]] | None = None


class ProviderManager:
    """Loads provider slots, picks the active one, and owns failover."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    # ------------------------------------------------------------- secrets --
    def _box(self) -> SecretBox:
        if self.settings.secret_encryption_key:
            return SecretBox(self.settings.secret_encryption_key)
        if self.settings.is_production:
            raise RuntimeError(
                "VOXBOOKING_SECRET_ENCRYPTION_KEY is required in production before storing provider credentials"
            )
        return dev_secret_box()

    @staticmethod
    def fingerprint(api_key: str) -> str:
        """Stable non-reversible fingerprint used to detect duplicate keys."""
        return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]

    # -------------------------------------------------------------- loading --
    def slots(self, db: Session) -> list[AIProviderConfiguration]:
        rows = {row.slot: row for row in db.query(AIProviderConfiguration).all()}
        ordered = []
        for slot_name in ProviderSlot.ORDER:
            row = rows.get(slot_name)
            if row is None:
                row = AIProviderConfiguration(
                    id=new_resource_id(),
                    slot=slot_name,
                    provider="groq",
                    model=self.settings.groq_model,
                    base_url=self.settings.groq_base_url,
                )
                db.add(row)
            ordered.append(row)
        db.commit()
        return ordered

    def _env_key_for_slot(self, slot_name: str) -> str | None:
        return {
            ProviderSlot.PRIMARY: self.settings.groq_api_key,
            ProviderSlot.SECONDARY: self.settings.groq_api_key_secondary,
            ProviderSlot.TERTIARY: self.settings.groq_api_key_tertiary,
        }.get(slot_name)

    def resolve_key(self, db: Session, slot: AIProviderConfiguration) -> str | None:
        """Stored (encrypted) key first, env fallback for the same slot."""
        if slot.encrypted_api_key:
            if not is_encrypted(slot.encrypted_api_key):
                logger.error("provider slot %s holds a non-encrypted key — ignoring it", slot.slot)
                return None
            try:
                return self._box().decrypt(slot.encrypted_api_key)
            except ValueError as exc:
                logger.error("provider slot %s decryption failed: %s", slot.slot, exc)
                return None
        return self._env_key_for_slot(slot.slot)

    # ------------------------------------------------------------ mutation --
    def set_key(
        self,
        db: Session,
        slot_name: str,
        api_key: str,
        *,
        model: str | None = None,
        base_url: str | None = None,
        label: str | None = None,
        enabled: bool | None = None,
        actor: str = "admin",
    ) -> AIProviderConfiguration:
        if slot_name not in ProviderSlot.ALL:
            raise ValueError(f"unknown slot: {slot_name}")
        api_key = api_key.strip()
        if not api_key:
            raise ValueError("api_key must not be empty")
        slots = {row.slot: row for row in self.slots(db)}
        row = slots[slot_name]
        fingerprint = self.fingerprint(api_key)
        for other in slots.values():
            if other.slot != slot_name and other.key_fingerprint == fingerprint:
                raise ValueError(f"this key is already stored in the '{other.slot}' slot")
        row.encrypted_api_key = self._box().encrypt(api_key)
        row.masked_preview = SecretBox.mask(api_key)
        row.key_fingerprint = fingerprint
        if model:
            row.model = model.strip()
        if base_url:
            row.base_url = base_url.strip().rstrip("/")
        if label is not None:
            row.label = label.strip() or None
        if enabled is not None:
            row.enabled = bool(enabled)
        row.provider = "groq"
        row.consecutive_failures = 0
        row.cooldown_until = None
        row.health_status = ProviderHealth.UNKNOWN
        db.commit()
        self._audit(db, actor, "provider.key_set", "ai_provider_slot", slot_name, success=True)
        return row

    def clear_key(self, db: Session, slot_name: str, *, actor: str = "admin") -> bool:
        slots = {row.slot: row for row in self.slots(db)}
        row = slots.get(slot_name)
        if row is None or not row.encrypted_api_key:
            return False
        row.encrypted_api_key = None
        row.masked_preview = None
        row.key_fingerprint = None
        row.health_status = ProviderHealth.UNKNOWN
        row.last_error_code = None
        row.last_error_message = None
        row.consecutive_failures = 0
        row.cooldown_until = None
        db.commit()
        self._audit(db, actor, "provider.key_cleared", "ai_provider_slot", slot_name, success=True)
        return True

    def set_enabled(self, db: Session, slot_name: str, enabled: bool, *, actor: str = "admin") -> None:
        slots = {row.slot: row for row in self.slots(db)}
        row = slots[slot_name]
        row.enabled = bool(enabled)
        if not enabled:
            row.cooldown_until = None
            row.health_status = ProviderHealth.DISABLED
        else:
            row.health_status = ProviderHealth.UNKNOWN
        db.commit()
        self._audit(db, actor, "provider.enabled_changed", "ai_provider_slot", slot_name, success=True,
                    detail={"enabled": bool(enabled)})

    def update_model(self, db: Session, slot_name: str, model: str, *, actor: str = "admin") -> None:
        slots = {row.slot: row for row in self.slots(db)}
        row = slots[slot_name]
        row.model = model.strip()
        db.commit()
        self._audit(db, actor, "provider.model_changed", "ai_provider_slot", slot_name, success=True,
                    detail={"model": row.model})

    # ------------------------------------------------------------ execution --
    def usable_slots(self, db: Session) -> list[AIProviderConfiguration]:
        now = utcnow()
        return [row for row in self.slots(db) if row.is_usable(now=now) and self.resolve_key(db, row)]

    def build_client(self, slot: AIProviderConfiguration, api_key: str) -> Any:
        """Groq is OpenAI-compatible: the existing chat client covers it."""
        from app.ai.llm import OpenAIChatClient

        return OpenAIChatClient(
            api_key=api_key,
            model=slot.model,
            base_url=slot.base_url,
            settings=self.settings,
        )

    def execute(self, db: Session, operation: Callable[[Any], Any], *, max_attempts: int = 3) -> ProviderOutcome:
        """Run ``operation(client)`` against the best slot, failing over.

        ``operation`` must call the provider and may raise anything; user
        errors (HTTP 400/422) abort immediately — another key cannot help.
        """
        attempts: list[dict[str, Any]] = []
        candidates = self.usable_slots(db)[:max_attempts]
        if not candidates:
            return ProviderOutcome(ok=False, error=RuntimeError("no provider configured"),
                                   error_class=ProviderFailureClass.AUTH, attempts=attempts, mode="offline")

        for index, slot in enumerate(candidates):
            api_key = self.resolve_key(db, slot) or ""
            if not api_key:
                continue
            client = self.build_client(slot, api_key)
            try:
                value = operation(client)
            except Exception as exc:
                error_class = classify_provider_exception(exc)
                attempts.append({"slot": slot.slot, "outcome": "failure", "error_class": error_class})
                self.record_failure(db, slot, error_class, exc)
                if error_class == ProviderFailureClass.BAD_REQUEST:
                    return ProviderOutcome(ok=False, error=exc, error_class=error_class,
                                           slot=slot.slot, attempts=attempts, mode="offline")
                logger.warning(
                    "provider slot %s failed (%s); failing over", slot.slot, error_class
                )
                continue
            attempts.append({"slot": slot.slot, "outcome": "success"})
            self.record_success(db, slot)
            return ProviderOutcome(
                ok=True,
                value=value,
                slot=slot.slot,
                provider=slot.provider,
                model=slot.model,
                mode="online" if index == 0 else "backup",
                attempts=attempts,
            )

        return ProviderOutcome(
            ok=False,
            error=RuntimeError("all provider slots failed"),
            error_class=ProviderFailureClass.UNKNOWN,
            attempts=attempts,
            mode="offline",
        )

    # -------------------------------------------------------------- health --
    def record_failure(self, db: Session, slot: AIProviderConfiguration, error_class: str, exc: Exception) -> None:
        now = utcnow()
        slot.last_error_at = now
        slot.last_error_code = error_class
        # Keep messages short and key-free.
        slot.last_error_message = f"{exc.__class__.__name__}: {str(exc)[:180]}"
        slot.consecutive_failures = (slot.consecutive_failures or 0) + 1
        slot.total_failures = (slot.total_failures or 0) + 1
        slot.total_requests = (slot.total_requests or 0) + 1
        backoff = min(COOLDOWN_BASE_SECONDS * (2 ** min(slot.consecutive_failures - 1, 5)), COOLDOWN_MAX_SECONDS)
        slot.cooldown_until = now + timedelta(seconds=backoff)
        slot.health_status = (
            ProviderHealth.FAILING if slot.consecutive_failures >= 3 else ProviderHealth.DEGRADED
        )
        db.commit()
        logger.info("provider slot %s failure recorded (class=%s cooldown=%ss)", slot.slot, error_class, backoff)

    def record_success(self, db: Session, slot: AIProviderConfiguration) -> None:
        now = utcnow()
        slot.last_success_at = now
        slot.consecutive_failures = 0
        slot.cooldown_until = None
        slot.health_status = ProviderHealth.HEALTHY
        slot.total_requests = (slot.total_requests or 0) + 1
        db.commit()

    # ------------------------------------------------------ status / probe --
    def status_report(self, db: Session) -> dict[str, Any]:
        now = utcnow()
        rows = self.slots(db)
        active = self.usable_slots(db)
        active_slot = active[0] if active else None
        return {
            "active_slot": active_slot.slot if active_slot else None,
            "active_provider": active_slot.provider if active_slot else None,
            "active_model": active_slot.model if active_slot else None,
            "operating_mode": "online" if active_slot else "offline",
            "slots": [self._slot_report(row, now) for row in rows],
        }

    def _slot_report(self, row: AIProviderConfiguration, now) -> dict[str, Any]:
        has_stored = bool(row.encrypted_api_key)
        has_env = bool(self._env_key_for_slot(row.slot))
        status = row.health_status
        if not row.enabled:
            status = ProviderHealth.DISABLED
        elif not has_stored and not has_env:
            status = ProviderHealth.UNKNOWN
        elif row.cooldown_until is not None and row.cooldown_until > now:
            status = ProviderHealth.COOLDOWN
        return {
            "slot": row.slot,
            "provider": row.provider,
            "label": row.label,
            "model": row.model,
            "base_url": row.base_url,
            "enabled": row.enabled,
            "has_stored_key": has_stored,
            "has_env_key": has_env,
            "masked_key": row.masked_preview or ("••••env" if has_env else None),
            "health_status": status,
            "last_success_at": row.last_success_at.isoformat() if row.last_success_at else None,
            "last_error_at": row.last_error_at.isoformat() if row.last_error_at else None,
            "last_error_code": row.last_error_code,
            "last_error_message": row.last_error_message,
            "consecutive_failures": row.consecutive_failures,
            "cooldown_seconds_left": (
                max(0, int((row.cooldown_until - now).total_seconds())) if row.cooldown_until else 0
            ),
            "total_requests": row.total_requests,
            "total_failures": row.total_failures,
        }

    def test_connection(self, db: Session, slot_name: str, *, api_key: str | None = None) -> dict[str, Any]:
        """Live probe of a slot: tiny chat completion. Updates health state."""
        slots = {row.slot: row for row in self.slots(db)}
        row = slots[slot_name]
        key = (api_key or "").strip() or self.resolve_key(db, row)
        if not key:
            return {"ok": False, "slot": slot_name, "error_code": "not_configured",
                    "message": "No API key stored for this slot (and no env fallback)."}
        base_url = row.base_url.rstrip("/")
        model = row.model
        started = time.monotonic()
        try:
            response = httpx.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 5,
                    "temperature": 0,
                },
                timeout=PROBE_TIMEOUT,
            )
        except httpx.TimeoutException as exc:
            self.record_failure(db, row, ProviderFailureClass.TIMEOUT, exc)
            return {"ok": False, "slot": slot_name, "error_code": ProviderFailureClass.TIMEOUT,
                    "message": "Connection timed out."}
        except httpx.HTTPError as exc:
            self.record_failure(db, row, ProviderFailureClass.NETWORK, exc)
            return {"ok": False, "slot": slot_name, "error_code": ProviderFailureClass.NETWORK,
                    "message": "Network error reaching the provider."}
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if response.status_code in (401, 403):
            exc = RuntimeError(f"HTTP {response.status_code}")
            self.record_failure(db, row, ProviderFailureClass.AUTH, exc)
            return {"ok": False, "slot": slot_name, "error_code": ProviderFailureClass.AUTH,
                    "message": "Authentication failed — the key was rejected."}
        if response.status_code == 429:
            exc = RuntimeError("HTTP 429")
            self.record_failure(db, row, ProviderFailureClass.RATE_LIMIT, exc)
            return {"ok": False, "slot": slot_name, "error_code": ProviderFailureClass.RATE_LIMIT,
                    "message": "Rate limit or quota reached on this key."}
        if response.status_code >= 400:
            exc = RuntimeError(f"HTTP {response.status_code}")
            error_class = (
                ProviderFailureClass.BAD_REQUEST
                if response.status_code in (400, 422)
                else ProviderFailureClass.PROVIDER
            )
            self.record_failure(db, row, error_class, exc)
            return {"ok": False, "slot": slot_name, "error_code": error_class,
                    "message": f"Provider returned HTTP {response.status_code}."}
        self.record_success(db, row)
        body = {}
        try:
            body = response.json()
        except ValueError:
            pass
        model_used = ((body.get("model") if isinstance(body, dict) else None) or model)
        return {"ok": True, "slot": slot_name, "model": model_used, "latency_ms": elapsed_ms,
                "message": "Connection successful."}

    def _audit(self, db: Session, actor: str, action: str, resource_type: str, resource_id: str,
               *, success: bool, detail: dict | None = None) -> None:
        db.add(AuditLog(
            actor_type=actor,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome="success" if success else "failure",
            detail=detail,
        ))
        db.commit()


class FailoverChatClient:
    """Drop-in ``OpenAIChatClient`` replacement backed by the slot chain.

    Implements the same ``chat(messages, tools=...)`` surface the live
    orchestrator expects, but routes every call through ``ProviderManager``:
    primary → secondary → tertiary, then raises ``LLMError`` so callers can
    degrade to the offline engine honestly.
    """

    def __init__(self, db: Session, manager: ProviderManager | None = None) -> None:
        self.db = db
        self.manager = manager or get_provider_manager()
        self.last_mode: str = "offline"
        self.last_slot: str | None = None
        self.last_provider: str | None = None
        self.last_model: str | None = None

    def chat(self, messages: list[dict[str, Any]], *, tools: list[dict[str, Any]] | None = None,
             temperature: float = 0.4, max_tokens: int = 700) -> Any:
        outcome = self.manager.execute(
            self.db,
            lambda client: client.chat(messages, tools=tools, temperature=temperature, max_tokens=max_tokens),
        )
        if not outcome.ok:
            raise _AllProvidersFailedError(
                outcome.error_class or ProviderFailureClass.UNKNOWN,
                outcome.attempts or [],
            )
        self.last_mode = outcome.mode
        self.last_slot = outcome.slot
        self.last_provider = outcome.provider
        self.last_model = outcome.model
        return outcome.value

    def probe(self) -> bool:
        """Cheap availability check used before starting live sessions."""
        return bool(self.manager.usable_slots(self.db))


class _AllProvidersFailedError(RuntimeError):
    """Internal: every slot failed; carries the last failure class."""

    def __init__(self, error_class: str, attempts: list[dict[str, Any]]) -> None:
        super().__init__(f"all provider slots failed (last={error_class})")
        self.error_class = error_class
        self.attempts = attempts


_manager: ProviderManager | None = None


def get_provider_manager(settings: Settings | None = None) -> ProviderManager:
    global _manager
    if _manager is None or settings is not None:
        _manager = ProviderManager(settings)
    return _manager


def reset_provider_manager() -> None:
    global _manager
    _manager = None


__all__ = [
    "FailoverChatClient",
    "ProviderFailureClass",
    "ProviderManager",
    "ProviderOutcome",
    "classify_provider_exception",
    "get_provider_manager",
    "reset_provider_manager",
]
