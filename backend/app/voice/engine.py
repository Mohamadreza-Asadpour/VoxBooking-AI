"""VoiceEngine — facade over sessions, conversations and orchestrators.

Resolves the honest operating mode:
* ``demo``   — no LLM credentials configured → built-in bilingual brain,
               no audio providers (browser text/typed flow or client STT).
* ``live``   — credentials present → OpenAI STT/TTS + LLM function calling;
               optional ephemeral Realtime tokens; optional LiveKit worker.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.ai.llm import LLMError
from app.ai.orchestrator import (
    DemoOrchestrator,
    LLMOrchestrator,
    TurnContext,
    TurnResult,
)
from app.ai.tools import BookingToolRegistry
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.security import NotFoundError, ValidationError
from app.models import Business
from app.voice.conversation import ConversationStore
from app.voice.session_manager import SessionHandle, VoiceSessionManager
from app.voice.stt import get_stt_provider
from app.voice.tts import get_tts_provider

logger = get_logger(__name__)

MAX_INPUT_CHARS = 2000


class VoiceEngine:
    """Single entry point used by the WebSocket API and tests."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.sessions = VoiceSessionManager(self.settings)
        self.stt_provider = get_stt_provider(self.settings)
        self.tts_provider = get_tts_provider(self.settings)

    # ---------------------------------------------------------------- mode
    @property
    def demo_mode(self) -> bool:
        return self.settings.demo_mode

    def health_flags(self) -> dict[str, Any]:
        flags = self.settings.integration_flags()
        return {
            "demo_mode": self.demo_mode,
            "live_voice": self.settings.live_voice_available,
            "active_sessions": self.sessions.active_count(),
            "providers": {
                "stt": self.stt_provider.name if self.stt_provider.configured else None,
                "tts": self.tts_provider.name if self.tts_provider and self.tts_provider.configured else None,
                "orchestrator": "builtin_demo" if self.demo_mode else "openai",
            },
            "integrations": flags,
        }

    # ------------------------------------------------------------- sessions
    def start_session(
        self,
        db: Session,
        *,
        mode: str | None = None,
        locale: str | None = None,
        channel: str = "web",
    ) -> dict[str, Any]:
        """Create a VoiceSession + Conversation row and return client setup."""
        requested_mode = (mode or ("demo" if self.demo_mode else "live")).lower()
        if requested_mode == "live" and not self.settings.live_voice_available:
            # env credentials absent — database-stored provider slots may still exist.
            from app.ai.providers import get_provider_manager

            if not get_provider_manager(self.settings).usable_slots(db):
                raise ValidationError(
                    "live voice mode requires provider credentials (environment keys or "
                    "AI Providers configured in Settings); use mode='demo'",
                    code="live_voice_not_configured",
                )
        if requested_mode not in ("demo", "live"):
            raise ValidationError(f"unknown voice mode: {requested_mode}", code="invalid_mode")

        business = db.query(Business).order_by(Business.created_at).first()
        if business is None:
            raise NotFoundError("no business configured", code="business_not_configured")
        settings_row = business.settings
        if settings_row is None:
            from app.services.business_settings import BusinessSettingsService

            settings_row = BusinessSettingsService(db).get_or_create(business)

        stt_name = self.stt_provider.name if self.stt_provider.configured else None
        tts_name = self.tts_provider.name if self.tts_provider and self.tts_provider.configured else None
        provider = "openai" if requested_mode == "live" else "builtin"
        handle = self.sessions.create_session(
            db,
            business=business,
            mode=requested_mode,
            locale=locale,
            provider=provider,
            stt_provider=stt_name,
            tts_provider=tts_name,
        )
        db.commit()

        payload: dict[str, Any] = {
            "session_id": handle.session_id,
            "conversation_id": handle.conversation_id,
            "mode": handle.mode,
            "mode_label": "Live Voice" if handle.mode == "live" else "Demo Voice",
            "demo_mode": handle.mode == "demo",
            "language": settings_row.default_language,
            "assistant_name": settings_row.assistant_name,
            "business_name": business.name,
            "providers": {"stt": stt_name, "tts": tts_name, "orchestrator": provider},
            "websocket_url": f"{self.settings.api_prefix}/voice/ws/{handle.session_id}",
        }
        if handle.mode == "live":
            payload["realtime"] = self._realtime_offer(db, settings_row)
        return payload

    def _realtime_offer(self, db: Session, settings_row) -> dict[str, Any] | None:
        """Ephemeral OpenAI Realtime token (only when configured)."""
        try:
            from app.voice.realtime import get_realtime_provider

            provider = get_realtime_provider(self.settings)
            if not provider.configured:
                return None
            token = provider.create_session_token(
                instructions=f"You are {settings_row.assistant_name}, a professional booking assistant.",
            )
            return {"provider": provider.name, **token}
        except Exception as exc:
            logger.warning("realtime token unavailable: %s", exc)
            return None

    # ---------------------------------------------------------------- turns
    def greeting(self, db: Session, session_id: str) -> TurnResult:
        handle = self.sessions.require(session_id)
        ctx, registry = self._build_context(db, handle)
        orchestrator = self._resolve_orchestrator(handle.mode, registry, db=db)
        result = orchestrator.greeting(ctx)
        self._persist_turn(db, handle, ctx, result, user_text=None)
        return result

    def handle_transcript(self, db: Session, session_id: str, text: str) -> TurnResult:
        handle = self.sessions.require(session_id)
        text = (text or "").strip()
        if not text:
            raise ValidationError("empty transcript", code="empty_transcript")
        if len(text) > MAX_INPUT_CHARS:
            raise ValidationError(
                f"transcript too long ({len(text)} > {MAX_INPUT_CHARS} chars)",
                code="transcript_too_long",
            )
        turn_number = self.sessions.advance_turn(session_id)
        logger.info("voice turn #%s session=%s", turn_number, session_id)

        ctx, registry = self._build_context(db, handle)
        orchestrator = self._resolve_orchestrator(handle.mode, registry, db=db)
        try:
            result = orchestrator.handle_turn(ctx, text)
        except LLMError as exc:
            # Every configured provider failed → degrade honestly to the
            # deterministic offline engine for this turn. The customer still
            # gets real booking/FAQ/ticket support instead of an error.
            logger.error("all AI providers failed this turn (%s) — switching to offline mode", exc)
            fallback = DemoOrchestrator(registry=registry, settings=self.settings)
            result = fallback.handle_turn(ctx, text)
            result.mode = "offline"
            result.provider = "builtin"
        self._persist_turn(db, handle, ctx, result, user_text=text)
        return result

    def end_session(self, db: Session, session_id: str, *, outcome: str | None = None) -> dict[str, Any]:
        handle = self.sessions.get(session_id)
        if handle is None:
            return {"session_id": session_id, "closed": False}
        store = ConversationStore(db)
        conversation = store.get_by_session(session_id)
        if conversation is not None:
            store.finish_conversation(conversation, outcome=outcome or "information", status="completed")
        db.commit()
        self.sessions.close_session(session_id)
        return {
            "session_id": session_id,
            "closed": True,
            "outcome": outcome or "information",
            "turns": handle.turn_count,
        }

    # ------------------------------------------------------------- internal
    def _build_context(self, db: Session, handle: SessionHandle) -> tuple[TurnContext, BookingToolRegistry]:
        store = ConversationStore(db)
        conversation = store.get_by_session(handle.session_id)
        if conversation is None:
            raise NotFoundError("conversation missing for session", code="conversation_missing")
        business = db.query(Business).filter(Business.id == conversation.business_id).first()
        if business is None:
            raise NotFoundError("business missing", code="business_missing")
        settings_row = business.settings
        if settings_row is None:
            from app.services.business_settings import BusinessSettingsService

            settings_row = BusinessSettingsService(db).get_or_create(business)
        registry = BookingToolRegistry(
            db=db, conversation_id=conversation.id, business=business, settings=self.settings
        )
        history = [
            {"role": message.role if message.role != "tool" else "user", "content": message.content or ""}
            for message in store.history(conversation, limit=12)
            if message.role in ("user", "assistant")
        ]
        ctx = TurnContext(
            db=db,
            session_id=handle.session_id,
            conversation_id=conversation.id,
            business=business,
            settings_row=settings_row,
            dialog_state=handle.dialog_state,
            history=history,
            locale=handle.locale,
        )
        return ctx, registry

    def _resolve_orchestrator(self, mode: str, registry: BookingToolRegistry, *, db: Session | None = None):
        if mode == "live":
            from app.services.system_settings import force_offline

            if db is not None and not force_offline(db):
                from app.ai.providers import FailoverChatClient, get_provider_manager

                client = FailoverChatClient(db, get_provider_manager(self.settings))
                if client.probe():
                    return LLMOrchestrator(settings=self.settings, registry=registry, client=client)
                logger.info("live mode requested but no usable provider slot — offline brain will answer")
            elif db is None and not self.settings.demo_mode:
                return LLMOrchestrator(settings=self.settings, registry=registry)
        return DemoOrchestrator(registry=registry, settings=self.settings)

    def _persist_turn(
        self,
        db: Session,
        handle: SessionHandle,
        ctx: TurnContext,
        result: TurnResult,
        *,
        user_text: str | None,
    ) -> None:
        store = ConversationStore(db)
        conversation = store.get_by_session(handle.session_id)
        if conversation is None:  # pragma: no cover - guarded upstream
            return
        if user_text is not None:
            store.append_message(conversation, role="user", content=user_text, language=result.language)
        for event in result.tool_events:
            store.append_message(
                conversation,
                role="tool",
                content=None,
                tool_name=event.get("tool"),
                tool_arguments=event.get("arguments"),
                tool_result=event.get("result"),
            )
        store.append_message(conversation, role="assistant", content=result.text, language=result.language)
        if result.customer_updates:
            self._link_customer(db, conversation, result.customer_updates)
        if result.booking_updates:
            for update in result.booking_updates:
                store.attach_booking(conversation, update.get("reference"))
        db.commit()

    def _link_customer(self, db: Session, conversation, updates: dict) -> None:
        from app.services.customers import CustomerService

        service = CustomerService(db, self.settings)
        customer = service.get_or_create(
            business_id=conversation.business_id,
            name=updates.get("name") or "Unknown",
            phone=updates.get("phone"),
            email=updates.get("email"),
            preferred_language=updates.get("language"),
        )
        conversation.customer_id = customer.id
        db.flush()


_engine: VoiceEngine | None = None


def get_engine() -> VoiceEngine:
    global _engine
    if _engine is None:
        _engine = VoiceEngine()
    return _engine


def reset_engine() -> None:
    global _engine
    _engine = None


__all__ = ["VoiceEngine", "get_engine", "reset_engine"]
