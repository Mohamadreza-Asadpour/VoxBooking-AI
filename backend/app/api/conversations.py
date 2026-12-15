"""Conversation endpoints (CRM-facing history)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db
from app.core.config import get_settings
from app.models import Conversation
from app.schemas.common import Page
from app.schemas.customers import ConversationBrief

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=Page[ConversationBrief])
def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    language: str | None = Query(None, max_length=8),
    mode: str | None = Query(None, pattern="^(demo|live)$"),
    outcome: str | None = None,
    db: Session = Depends(get_db),
):
    from app.booking.service import BookingService

    business = BookingService(db, get_settings()).get_business()
    conditions = [Conversation.business_id == business.id]
    if language:
        conditions.append(Conversation.language == language)
    if mode:
        conditions.append(Conversation.mode == mode)
    if outcome:
        conditions.append(Conversation.outcome == outcome)

    rows = (
        db.execute(
            select(Conversation)
            .where(*conditions)
            .order_by(Conversation.started_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    from sqlalchemy import func

    total = int(db.execute(select(func.count(Conversation.id)).where(*conditions)).scalar() or 0)
    return Page.build(
        items=[ConversationBrief.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{conversation_id}")
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
):
    conversation = (
        db.execute(
            select(Conversation).options(selectinload(Conversation.messages)).where(Conversation.id == conversation_id)
        )
        .scalars()
        .first()
    )
    if conversation is None:
        from app.core.security import NotFoundError

        raise NotFoundError(f"conversation {conversation_id} does not exist")

    messages = sorted(conversation.messages, key=lambda m: m.sequence)
    return {
        "id": conversation.id,
        "session_id": conversation.session_id,
        "language": conversation.language,
        "mode": conversation.mode,
        "provider": conversation.provider,
        "status": conversation.status,
        "outcome": conversation.outcome,
        "booking_reference": conversation.booking_reference,
        "started_at": conversation.started_at,
        "ended_at": conversation.ended_at,
        "duration_seconds": conversation.duration_seconds,
        "message_count": conversation.message_count,
        "messages": [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "language": message.language,
                "tool_name": message.tool_name,
                "tool_arguments": message.tool_arguments,
                "tool_result": message.tool_result,
                "latency_ms": message.latency_ms,
                "sequence": message.sequence,
                "created_at": message.created_at,
            }
            for message in messages
        ],
    }
