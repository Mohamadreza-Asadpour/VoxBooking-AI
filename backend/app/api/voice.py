"""Voice session REST + WebSocket endpoints.

WebSocket protocol (JSON, one object per message) — see docs/voice-ai.md:

Client → Server
    {"type": "ping"}
    {"type": "transcript", "text": "...", "final": true}
    {"type": "interrupt"}
    {"type": "end"}

Server → Client
    {"type": "session.ready", ...}
    {"type": "state", "state": "listening|processing|speaking|idle"}
    {"type": "assistant.message", "text", "language", "turn"}
    {"type": "tool.call", "name", "arguments"} / {"type": "tool.result", ...}
    {"type": "booking.update", "reference", "status", "action"}
    {"type": "audio.delta", "audio": "<base64 mp3>", "format": "mp3"}  (live only)
    {"type": "audio.unavailable", "reason"}                             (honest demo state)
    {"type": "conversation.summary", "outcome", "turns"}
    {"type": "error", "code", "message"} / {"type": "pong"}
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_db
from app.core.logging import get_logger
from app.core.security import AppError
from app.voice.engine import get_engine

logger = get_logger(__name__)

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/sessions")
def create_voice_session(
    payload: dict | None = None,
    db: Session = Depends(get_db),
):
    engine = get_engine()
    body = payload or {}
    setup = engine.start_session(
        db,
        mode=body.get("mode"),
        locale=body.get("locale"),
        channel=body.get("channel", "web"),
    )
    return setup


@router.delete("/sessions/{session_id}")
def end_voice_session(session_id: str, db: Session = Depends(get_db)):
    engine = get_engine()
    return engine.end_session(db, session_id)


@router.post("/transcribe")
async def transcribe_audio(
    audio: bytes = File(...),
    language: str | None = Form(default=None),
    audio_format: str = Form(default="wav"),
):
    """Server-side STT (Groq whisper-large-v3 → OpenAI whisper-1).

    Uses credentials from Settings → AI Providers (encrypted slots) first,
    then environment variables. Returns an honest error when nothing is
    configured — transcripts are never fabricated.
    """
    from app.database.session import get_manager
    from app.voice.stt import resolve_stt_for_request

    db = get_manager().session_factory()
    try:
        provider, source = resolve_stt_for_request(db)
    finally:
        db.close()
    if provider is None or not provider.configured:
        raise AppError(
            "speech-to-text is not configured (add a Groq or OpenAI key in Settings → AI Providers)",
            code="stt_not_configured",
        )
    try:
        transcript = await run_in_threadpool(
            provider.transcribe, audio, audio_format=audio_format, language=language
        )
    except Exception as exc:
        logger.warning("transcription failed: %s", exc)
        raise AppError(
            "the speech provider could not process this audio", code="transcription_failed"
        ) from exc
    return {
        "text": transcript.text,
        "language": transcript.language,
        "provider": transcript.provider,
        "source": source,
    }


@router.websocket("/ws/{session_id}")
async def voice_ws(websocket: WebSocket, session_id: str):
    engine = get_engine()
    handle = engine.sessions.get(session_id)
    await websocket.accept()
    if handle is None:
        await websocket.send_json(
            {
                "type": "error",
                "code": "voice_session_not_found",
                "message": "session does not exist or expired; create one via POST /voice/sessions",
            }
        )
        await websocket.close(code=4404)
        return

    engine.sessions.mark_connected(session_id)
    await websocket.send_json(
        {
            "type": "session.ready",
            "session_id": session_id,
            "mode": handle.mode,
            "provider": handle.provider,
            "tts_available": bool(engine.tts_provider and engine.tts_provider.configured),
        }
    )
    outcome = None

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {
                        "type": "error",
                        "code": "bad_json",
                        "message": "messages must be JSON objects",
                    }
                )
                continue

            mtype = message.get("type")
            if mtype == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if mtype == "greeting":
                greeting = await run_in_threadpool(_greeting_sync, session_id)
                await websocket.send_json(
                    {
                        "type": "assistant.message",
                        "text": greeting.text,
                        "language": greeting.language,
                        "turn": 0,
                        "mode": greeting.mode,
                        "provider": greeting.provider,
                    }
                )
                await websocket.send_json({"type": "state", "state": "listening"})
                continue

            if mtype == "interrupt":
                await websocket.send_json({"type": "state", "state": "listening"})
                continue

            if mtype == "end":
                outcome = message.get("outcome")
                summary = await _end_summary(engine, session_id, outcome)
                await websocket.send_json(summary)
                await websocket.close(code=1000)
                break

            if mtype == "transcript":
                text = (message.get("text") or "").strip()
                if not text:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "empty_transcript",
                            "message": "empty transcript",
                        }
                    )
                    continue
                await websocket.send_json({"type": "state", "state": "processing"})
                result = await run_in_threadpool(_handle_transcript_sync, session_id, text)
                if result is None:  # session expired mid-conversation
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "voice_session_not_found",
                            "message": "session expired",
                        }
                    )
                    await websocket.close(code=4404)
                    break

                for event in result.tool_events:
                    await websocket.send_json(
                        {
                            "type": "tool.call",
                            "name": event.get("tool"),
                            "arguments": event.get("arguments"),
                            "result": event.get("result"),
                        }
                    )
                for update in result.booking_updates:
                    await websocket.send_json(
                        {
                            "type": "booking.update",
                            **update,
                        }
                    )
                await websocket.send_json(
                    {
                        "type": "assistant.message",
                        "text": result.text,
                        "language": result.language,
                        "turn": handle.turn_count,
                        "mode": result.mode,
                        "provider": result.provider,
                    }
                )
                await _send_audio_if_available(engine, websocket, result.text, result.language)
                await websocket.send_json({"type": "state", "state": "listening"})
                continue

            await websocket.send_json(
                {
                    "type": "error",
                    "code": "unknown_type",
                    "message": f"unsupported message type: {mtype!r}",
                }
            )
    except WebSocketDisconnect:
        logger.info("voice websocket disconnected: %s", session_id)
    except Exception:
        logger.exception("voice websocket failure: %s", session_id)
        try:
            await websocket.send_json({"type": "error", "code": "internal_error", "message": "voice session error"})
            await websocket.close(code=1011)
        except Exception:
            pass
    finally:
        try:
            await run_in_threadpool(_end_session_sync, session_id, outcome)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# sync helpers (DB work runs on the threadpool)
# ---------------------------------------------------------------------------
def _greeting_sync(session_id: str):
    from app.database.session import get_manager

    engine = get_engine()
    db = get_manager().session_factory()
    try:
        return engine.greeting(db, session_id)
    finally:
        db.close()


def _handle_transcript_sync(session_id: str, text: str):
    from app.database.session import get_manager

    engine = get_engine()
    db = get_manager().session_factory()
    try:
        return engine.handle_transcript(db, session_id, text)
    except AppError as exc:
        return exc
    finally:
        db.close()


def _end_session_sync(session_id: str, outcome: str | None):
    from app.database.session import get_manager

    engine = get_engine()
    db = get_manager().session_factory()
    try:
        return engine.end_session(db, session_id, outcome=outcome)
    finally:
        db.close()


async def _end_summary(engine, session_id: str, outcome: str | None) -> dict:
    summary = await run_in_threadpool(_end_session_sync, session_id, outcome)
    return {
        "type": "conversation.summary",
        "outcome": summary.get("outcome"),
        "turns": summary.get("turns", 0),
        "closed": summary.get("closed", False),
    }


async def _send_audio_if_available(engine, websocket: WebSocket, text: str, language: str) -> None:
    """Stream TTS audio when configured AND the provider speaks this language.

    Both checks are honest: without a provider, or when the provider cannot
    pronounce the detected language, the client is told exactly why there is
    no audio instead of receiving a silent/garbled result.
    """
    import base64

    provider = engine.tts_provider
    if provider is None or not provider.configured:
        await websocket.send_json(
            {
                "type": "audio.unavailable",
                "reason": "demo mode: no TTS provider configured "
                "(set VOXBOOKING_ELEVENLABS_API_KEY or VOXBOOKING_OPENAI_API_KEY for voice output)",
            }
        )
        return
    if hasattr(provider, "supports_language") and not provider.supports_language(language):
        await websocket.send_json(
            {
                "type": "audio.unavailable",
                "reason": f"the configured TTS provider ({provider.name}) does not "
                f"support language '{language}'; text reply continues without audio",
            }
        )
        return
    try:
        speech = await run_in_threadpool(provider.synthesize, text, language=language)
        await websocket.send_json(
            {
                "type": "audio.delta",
                "audio": base64.b64encode(speech.audio).decode("ascii"),
                "format": speech.audio_format,
                "provider": speech.provider,
            }
        )
    except Exception as exc:
        logger.warning("tts synthesis failed: %s", exc)
        await websocket.send_json(
            {"type": "audio.unavailable", "reason": f"TTS provider error: {exc.__class__.__name__}"}
        )


__all__ = ["router"]
