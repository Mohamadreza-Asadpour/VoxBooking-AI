"""VoiceSessionManager — in-process registry + DB lifecycle for sessions."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.database.base import utcnow
from app.models import VoiceSession
from app.voice.conversation import ConversationStore, new_session_id

logger = get_logger(__name__)

SESSION_TTL_MINUTES = 30


@dataclass
class SessionHandle:
    """Runtime state for one active voice session (no secrets persisted)."""

    session_id: str
    conversation_id: str
    mode: str
    provider: str
    locale: str
    dialog_state: dict = field(default_factory=dict)
    connected: bool = False
    turn_count: int = 0
    created_at: object = None


class VoiceSessionManager:
    """Creates, tracks and closes voice sessions (thread-safe)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionHandle] = {}

    # ---------------------------------------------------------------- create
    def create_session(
        self,
        db: Session,
        *,
        business: object,
        mode: str,
        provider: str,
        locale: str | None = None,
        stt_provider: str | None = None,
        tts_provider: str | None = None,
    ) -> SessionHandle:
        session_id = new_session_id()
        language = (locale or self.settings.default_language).split("-", 1)[0].lower()
        store = ConversationStore(db)
        conversation = store.start_conversation(
            business_id=business.id,
            session_id=session_id,
            mode=mode,
            provider=provider,
            language=language,
        )
        voice_session = VoiceSession(
            conversation_id=conversation.id,
            mode=mode,
            provider=provider,
            stt_provider=stt_provider,
            tts_provider=tts_provider,
            locale=locale or self.settings.default_language,
            status="created",
        )
        db.add(voice_session)
        db.flush()

        handle = SessionHandle(
            session_id=session_id,
            conversation_id=conversation.id,
            mode=mode,
            provider=provider,
            locale=locale or self.settings.default_language,
            created_at=utcnow(),
        )
        with self._lock:
            self._cleanup_expired_locked()
            self._sessions[session_id] = handle
        logger.info("voice session created: %s (mode=%s)", session_id, mode)
        return handle

    # ----------------------------------------------------------------- state
    def get(self, session_id: str) -> SessionHandle | None:
        with self._lock:
            return self._sessions.get(session_id)

    def require(self, session_id: str) -> SessionHandle:
        handle = self.get(session_id)
        if handle is None:
            from app.core.security import NotFoundError

            raise NotFoundError(
                f"voice session {session_id} not found or expired",
                code="voice_session_not_found",
            )
        return handle

    def mark_connected(self, session_id: str) -> None:
        self.require(session_id).connected = True

    def advance_turn(self, session_id: str) -> int:
        handle = self.require(session_id)
        handle.turn_count += 1
        return handle.turn_count

    def update_dialog_state(self, session_id: str, mutate) -> dict:
        """Apply ``mutate(state_dict)`` under lock and return a copy."""
        handle = self.require(session_id)
        with self._lock:
            mutate(handle.dialog_state)
            return dict(handle.dialog_state)

    def dialog_state(self, session_id: str) -> dict:
        return dict(self.require(session_id).dialog_state)

    # ----------------------------------------------------------------- close
    def close_session(self, session_id: str, *, status: str = "closed", error: str | None = None) -> None:
        with self._lock:
            handle = self._sessions.pop(session_id, None)
        if handle is None:
            return
        db = self._session_factory()
        try:
            row = (
                db.execute(
                    select(VoiceSession)
                    .where(VoiceSession.conversation_id == handle.conversation_id)
                    .order_by(VoiceSession.created_at.desc())
                )
                .scalars()
                .first()
            )
            if row is not None:
                row.status = status
                row.error_message = error
                row.ended_at = utcnow()
            db.commit()
        finally:
            db.close()
        logger.info("voice session closed: %s (status=%s)", session_id, status)

    def active_count(self) -> int:
        with self._lock:
            return len(self._sessions)

    # -------------------------------------------------------------- internal
    def _cleanup_expired_locked(self) -> None:
        """Evict sessions idle beyond the TTL (connected + active ones too)."""
        cutoff = utcnow() - timedelta(minutes=SESSION_TTL_MINUTES)
        expired = [
            session_id
            for session_id, handle in self._sessions.items()
            if handle.created_at is not None and handle.created_at < cutoff
        ]
        for session_id in expired:
            del self._sessions[session_id]
            logger.info("voice session expired: %s", session_id)

    def _session_factory(self) -> Session:
        from app.database.session import get_manager

        return get_manager().session_factory()


__all__ = ["SESSION_TTL_MINUTES", "SessionHandle", "VoiceSessionManager"]
