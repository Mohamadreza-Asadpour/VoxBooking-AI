"""Chat service — the text-chat entry point to the SAME conversation engine.

Voice and chat share:
* one ``Conversation``/``ConversationMessage`` store,
* one ``BookingToolRegistry`` (real booking + support tools),
* one orchestrator stack (live provider failover → offline deterministic
  brain), so behaviour and data stay consistent across channels.

Unlike voice sessions (in-memory handles), chat dialog state persists in the
``conversations.metadata`` JSON column — a server restart or multiple workers
never loses an in-progress booking flow. ``date``/``time`` objects inside the
state are encoded with type sentinels so they survive JSON round-trips
faithfully (``{"__type": "date", "value": "2026-12-19"}``).
"""

from __future__ import annotations

from datetime import date
from datetime import time as time_of_day
from typing import Any

from sqlalchemy.orm import Session

from app.ai import nlu
from app.ai.orchestrator import DemoOrchestrator, LLMError, LLMOrchestrator, TurnContext, TurnResult
from app.ai.providers import FailoverChatClient, get_provider_manager
from app.ai.tools import BookingToolRegistry
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.security import NotFoundError, ValidationError, new_resource_id
from app.database.base import utcnow
from app.models import Business, Conversation, ConversationStatus, Customer
from app.services.customers import CustomerService
from app.voice.conversation import ConversationStore
from app.voice.engine import MAX_INPUT_CHARS

logger = get_logger(__name__)

DIALOG_STATE_KEY = "dialog_state"


def register_or_identify_customer(
    db: Session,
    business: Business,
    *,
    first_name: str,
    last_name: str,
    phone: str | None,
    email: str | None,
    language: str = "en",
    settings: Settings | None = None,
) -> Customer:
    """Create or match the chat customer; at least one contact is required."""
    first_name = (first_name or "").strip()
    last_name = (last_name or "").strip()
    if not first_name or not last_name:
        raise ValidationError("first name and last name are required", code="invalid_customer")
    phone = (phone or "").strip() or None
    email = (email or "").strip().lower() or None
    if not phone and not email:
        raise ValidationError("a phone number or email is required", code="invalid_customer")
    from app.schemas.customers import normalize_phone

    if phone:
        normalized = normalize_phone(phone)
        if normalized is None:
            raise ValidationError(
                "the phone number does not look valid (use digits, +, spaces or dashes)",
                code="invalid_phone",
            )
        phone = normalized
    service = CustomerService(db, settings or get_settings())
    return service.get_or_create(
        business_id=business.id,
        name=f"{first_name} {last_name}".strip()[:120],
        phone=phone,
        email=email,
        preferred_language=language,
    )


class ChatService:
    """Runs chat turns through the shared orchestrator stack."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.store = ConversationStore(db)

    # ------------------------------------------------------------- sessions
    def business(self) -> Business:
        business = self.db.query(Business).order_by(Business.created_at).first()
        if business is None:  # pragma: no cover — seeding guarantees one
            raise NotFoundError("no business configured", code="business_not_configured")
        return business

    def start_session(
        self,
        *,
        customer: Customer,
        language: str | None = None,
    ) -> dict[str, Any]:
        business = self.business()
        lang = (
            language
            if language in ("en", "fa")
            else customer.preferred_language or business.settings.default_language
        )
        session_id = new_resource_id() + new_resource_id()[:16]  # 48 chars, unguessable
        conversation = Conversation(
            session_id=session_id,
            business_id=business.id,
            customer_id=customer.id,
            channel="chat",
            mode="chat",
            language=lang,
            status=ConversationStatus.ACTIVE,
            started_at=utcnow(),
            meta={DIALOG_STATE_KEY: {}, "customer_name": customer.name},
        )
        self.db.add(conversation)
        self.db.commit()

        ctx, registry = self._build_context(conversation)
        orchestrator = self._resolve_orchestrator(ctx, registry)
        result = orchestrator.greeting(ctx)
        self._persist_turn(conversation, ctx, result, user_text=None)
        logger.info("chat session started session=%s customer=%s", session_id, customer.id)
        return {
            "session_id": session_id,
            "conversation_id": conversation.id,
            "customer_id": customer.id,
            "customer_name": customer.name,
            "language": lang,
            "greeting": result.text,
            "mode": result.mode,
            "provider": result.provider,
        }

    def require_conversation(self, session_id: str) -> Conversation:
        conversation = (
            self.db.query(Conversation).filter(Conversation.session_id == session_id).first()
        )
        if conversation is None:
            raise NotFoundError("chat session not found or expired", code="chat_session_not_found")
        if conversation.status != ConversationStatus.ACTIVE:
            raise ValidationError("this chat session has ended", code="chat_session_ended")
        return conversation

    # --------------------------------------------------------------- turns
    def handle_message(self, session_id: str, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValidationError("message must not be empty", code="empty_message")
        if len(text) > MAX_INPUT_CHARS:
            raise ValidationError(
                f"message too long ({len(text)} > {MAX_INPUT_CHARS} chars)", code="message_too_long"
            )
        conversation = self.require_conversation(session_id)
        ctx, registry = self._build_context(conversation)
        orchestrator = self._resolve_orchestrator(ctx, registry)
        try:
            result = orchestrator.handle_turn(ctx, text)
        except LLMError as exc:
            # All provider slots failed → honest offline degradation.
            logger.error("chat turn: all AI providers failed (%s) — offline brain answers", exc)
            fallback = DemoOrchestrator(registry=registry, settings=self.settings)
            result = fallback.handle_turn(ctx, text)
            result.mode = "offline"
            result.provider = "builtin"
        self._persist_turn(conversation, ctx, result, user_text=text)
        return {
            "session_id": session_id,
            "reply": result.text,
            "language": result.language,
            "mode": result.mode,
            "provider": result.provider,
            "state": result.state,
            "outcome": result.outcome_hint,
            "tool_events": result.tool_events,
            "booking_updates": result.booking_updates,
        }

    def history(self, session_id: str, *, limit: int = 50) -> dict[str, Any]:
        conversation = self.require_conversation(session_id)
        messages = self.store.history(conversation, limit=limit)
        return {
            "session_id": session_id,
            "language": conversation.language,
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    "language": m.language,
                    "created_at": m.created_at.isoformat(),
                }
                for m in messages
                if m.role in ("user", "assistant")
            ],
        }

    # ------------------------------------------------------------ internals
    def _build_context(self, conversation: Conversation) -> tuple[TurnContext, BookingToolRegistry]:
        business = (
            self.db.query(Business).filter(Business.id == conversation.business_id).first()
        )
        if business is None:  # pragma: no cover
            raise NotFoundError("business missing", code="business_missing")
        settings_row = business.settings
        if settings_row is None:
            from app.services.business_settings import BusinessSettingsService

            settings_row = BusinessSettingsService(self.db).get_or_create(business)
        registry = BookingToolRegistry(
            db=self.db,
            conversation_id=conversation.id,
            business=business,
            settings=self.settings,
        )
        history = [
            {"role": m.role, "content": m.content or ""}
            for m in self.store.history(conversation, limit=12)
            if m.role in ("user", "assistant")
        ]
        meta = conversation.meta or {}
        dialog_state = _decode_dialog_state(meta.get(DIALOG_STATE_KEY) or {})
        ctx = TurnContext(
            db=self.db,
            session_id=conversation.session_id,
            conversation_id=conversation.id,
            business=business,
            settings_row=settings_row,
            dialog_state=dialog_state,
            history=history,
            locale=conversation.language,
        )
        return ctx, registry

    def _resolve_orchestrator(self, ctx: TurnContext, registry: BookingToolRegistry):
        """Live brain when any provider slot is usable; offline brain otherwise.

        An admin can pin the platform offline (Settings → Offline → force
        offline), which skips live providers entirely.
        """
        from app.services.system_settings import force_offline

        if not force_offline(self.db):
            client = FailoverChatClient(self.db, get_provider_manager(self.settings))
            if client.probe():
                return LLMOrchestrator(settings=self.settings, registry=registry, client=client)
        return DemoOrchestrator(registry=registry, settings=self.settings)

    def _persist_turn(
        self, conversation: Conversation, ctx: TurnContext, result: TurnResult, *, user_text: str | None
    ) -> None:
        if user_text is not None:
            self.store.append_message(
                conversation, role="user", content=user_text, language=nlu.detect_language(user_text)
            )
        for event in result.tool_events:
            self.store.append_message(
                conversation,
                role="tool",
                content=None,
                tool_name=event.get("tool"),
                tool_arguments=event.get("arguments"),
                tool_result=event.get("result"),
            )
        self.store.append_message(
            conversation, role="assistant", content=result.text, language=result.language
        )
        if result.customer_updates:
            self._link_customer(conversation, result.customer_updates)
        if result.booking_updates:
            for update in result.booking_updates:
                self.store.attach_booking(conversation, update.get("reference"))
        # Persist dialog state (ctx mutates it in place) so the booking flow
        # survives server restarts and multiple workers; date/time objects are
        # encoded with sentinels so JSON round-trips keep their types.
        meta = dict(conversation.meta or {})
        meta[DIALOG_STATE_KEY] = _encode_dialog_state(ctx.dialog_state)
        meta["last_mode"] = result.mode
        meta["last_provider"] = result.provider
        conversation.meta = meta
        conversation.message_count = len(conversation.messages)
        if result.language in ("en", "fa"):
            conversation.language = result.language
        self.db.commit()

    def _link_customer(self, conversation: Conversation, updates: dict) -> None:
        service = CustomerService(self.db, self.settings)
        customer = service.get_or_create(
            business_id=conversation.business_id,
            name=updates.get("name") or "Unknown",
            phone=updates.get("phone"),
            email=updates.get("email"),
            preferred_language=updates.get("language"),
        )
        conversation.customer_id = customer.id
        self.db.flush()


def _encode_dialog_state(state: dict) -> dict:
    """Make a dialog state JSON-safe (date/time → typed sentinels)."""

    def walk(value: Any) -> Any:
        if isinstance(value, date):
            return {"__type": "date", "value": value.isoformat()}
        if isinstance(value, time_of_day):
            return {"__type": "time", "value": value.strftime("%H:%M")}
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [walk(item) for item in value]
        return value

    return walk(state)


def _decode_dialog_state(state: dict) -> dict:
    """Restore date/time objects from their JSON sentinels."""

    def walk(value: Any) -> Any:
        if isinstance(value, dict):
            marker = value.get("__type")
            if marker == "date" and isinstance(value.get("value"), str):
                return date.fromisoformat(value["value"])
            if marker == "time" and isinstance(value.get("value"), str):
                return time_of_day.fromisoformat(value["value"])
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        return value

    return walk(state)


__all__ = ["DIALOG_STATE_KEY", "ChatService", "register_or_identify_customer"]
