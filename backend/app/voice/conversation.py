"""ConversationStore — persistence for voice conversations and messages."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import new_resource_id
from app.database.base import utcnow
from app.models import (
    Conversation,
    ConversationMessage,
    ConversationStatus,
)


class ConversationStore:
    """DB-backed conversation history for every voice/text session."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def start_conversation(
        self,
        *,
        business_id: str,
        session_id: str,
        mode: str,
        provider: str,
        language: str,
        channel: str = "web",
    ) -> Conversation:
        conversation = Conversation(
            session_id=session_id,
            business_id=business_id,
            mode=mode,
            provider=provider,
            language=language,
            channel=channel,
            status=ConversationStatus.ACTIVE,
            started_at=utcnow(),
        )
        self.db.add(conversation)
        self.db.flush()
        return conversation

    def get_by_session(self, session_id: str) -> Conversation | None:
        stmt = select(Conversation).where(Conversation.session_id == session_id)
        return self.db.execute(stmt).scalars().first()

    def append_message(
        self,
        conversation: Conversation,
        *,
        role: str,
        content: str | None = None,
        language: str | None = None,
        tool_name: str | None = None,
        tool_arguments: dict | None = None,
        tool_result: dict | None = None,
        latency_ms: int | None = None,
    ) -> ConversationMessage:
        message = ConversationMessage(
            conversation_id=conversation.id,
            role=role,
            content=content,
            language=language,
            tool_name=tool_name,
            tool_arguments=tool_arguments,
            tool_result=tool_result,
            latency_ms=latency_ms,
            sequence=conversation.message_count,
        )
        self.db.add(message)
        conversation.message_count += 1
        conversation.language = language or conversation.language
        self.db.flush()
        return message

    def link_customer(self, conversation: Conversation, customer_id: str | None) -> None:
        conversation.customer_id = customer_id
        self.db.flush()

    def attach_booking(self, conversation: Conversation, reference: str | None) -> None:
        if reference:
            conversation.booking_reference = reference
            self.db.flush()

    def finish_conversation(
        self,
        conversation: Conversation,
        *,
        outcome: str | None = None,
        status: str = ConversationStatus.COMPLETED,
    ) -> Conversation:
        now = utcnow()
        conversation.ended_at = now
        conversation.status = status
        if outcome:
            conversation.outcome = outcome
        started = conversation.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=now.tzinfo)
        conversation.duration_seconds = max(0, int((now - started).total_seconds()))
        self.db.flush()
        return conversation

    def history(self, conversation: Conversation, *, limit: int = 40) -> list[ConversationMessage]:
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id)
            .order_by(ConversationMessage.sequence.desc())
            .limit(limit)
        )
        return list(reversed(self.db.execute(stmt).scalars().all()))

    def recent_conversations(self, *, business_id: str, limit: int = 25) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.business_id == business_id)
            .order_by(Conversation.started_at.desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())


def new_session_id() -> str:
    return f"vs_{new_resource_id()}"


__all__ = ["ConversationStore", "new_session_id"]
