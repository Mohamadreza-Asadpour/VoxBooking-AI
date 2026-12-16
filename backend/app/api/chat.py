"""Public chat endpoints for the floating website chatbot.

Flow:
1. ``POST /chat/sessions`` — compact registration (first/last name, mobile,
   email) → customer identified/created → chat conversation opened →
   personalised welcome message. The returned ``session_id`` is the chat
   bearer credential (random 48-hex, server-side session row).
2. ``POST /chat/sessions/{session_id}/messages`` — a turn through the shared
   conversation engine (same brain, tools and data as the voice assistant).
3. ``GET  /chat/sessions/{session_id}/messages`` — history for the widget.
4. ``GET  /chat/config`` — public-safe widget configuration.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.security import ValidationError
from app.services.chat import ChatService, register_or_identify_customer

router = APIRouter(prefix="/chat", tags=["chat"])

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$"


class ChatSessionRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=60)
    last_name: str = Field(min_length=1, max_length=60)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    language: str = Field(default="en", max_length=8)

    @field_validator("first_name", "last_name")
    @classmethod
    def _strip_names(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str | None) -> str | None:
        import re

        if value is None:
            return value
        value = value.strip()
        if value and not re.match(EMAIL_PATTERN, value):
            raise ValueError("email address is not valid")
        return value or None

    @field_validator("language")
    @classmethod
    def _valid_language(cls, value: str) -> str:
        return value if value in ("en", "fa") else "en"


class ChatMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message must not be empty")
        return value


@router.post("/sessions", status_code=201)
def create_chat_session(
    payload: ChatSessionRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Register (first use) or identify (returning) a customer, open a chat session."""
    from app.models import Business

    business = db.query(Business).order_by(Business.created_at).first()
    if business is None:  # pragma: no cover — seeding guarantees one
        raise ValidationError("no business configured", code="business_not_configured")
    customer = register_or_identify_customer(
        db,
        business,
        first_name=payload.first_name,
        last_name=payload.last_name,
        phone=payload.phone,
        email=payload.email,
        language=payload.language,
        settings=settings,
    )
    service = ChatService(db, settings)
    return service.start_session(customer=customer, language=payload.language)


@router.post("/sessions/{session_id}/messages")
def send_chat_message(
    session_id: str,
    payload: ChatMessageRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = ChatService(db, settings)
    return service.handle_message(session_id, payload.text)


@router.get("/sessions/{session_id}/messages")
def chat_history(
    session_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    service = ChatService(db, settings)
    return service.history(session_id)


@router.delete("/sessions/{session_id}")
def end_chat_session(
    session_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    from app.voice.conversation import ConversationStore

    service = ChatService(db, settings)
    conversation = service.require_conversation(session_id)
    ConversationStore(db).finish_conversation(conversation, outcome="information", status="completed")
    db.commit()
    return {"ok": True, "session_id": session_id, "closed": True}


@router.get("/config")
def chat_config(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Public widget configuration (no secrets)."""
    from app.ai.providers import get_provider_manager
    from app.models import Business
    from app.services.system_settings import force_offline
    from app.services.system_settings import load as load_system_settings

    business = db.query(Business).order_by(Business.created_at).first()
    defaults = {
        "enabled": True,
        "business_name": business.name if business else "VoxBooking AI",
        "require_registration": True,
        "required_fields": ["first_name", "last_name", "phone", "email"],
        "language": "en",
        "welcome_message": "",
        "support_available": True,
    }
    config = {**defaults, **load_system_settings(db).get("chatbot", {})}
    manager = get_provider_manager(get_settings())
    try:
        online = bool(manager.usable_slots(db)) and not force_offline(db)
    except Exception:
        online = False
    config["operating_mode"] = "online" if online else "offline"
    return config


__all__ = ["router"]
