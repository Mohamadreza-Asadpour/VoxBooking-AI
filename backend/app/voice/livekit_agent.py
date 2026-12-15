"""LiveKit Agents worker definition (real integration, requires credentials).

This module wires VoxBooking's booking tools into a LiveKit Agents pipeline:

    Browser → LiveKit room → livekit-agents worker
        → Silero VAD → OpenAI STT → VoxBooking LLM (tool calling) → ElevenLabs/OpenAI TTS

The ``livekit-agents`` package is optional. Importing this module is always
safe; ``create_worker()`` raises an explicit, honest NotConfiguredError with
setup instructions when the package or credentials are missing. Nothing here
pretends LiveKit is connected.
"""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

REQUIRED_ENV = (
    "VOXBOOKING_LIVEKIT_URL",
    "VOXBOOKING_LIVEKIT_API_KEY",
    "VOXBOOKING_LIVEKIT_API_SECRET",
)


class LiveKitNotConfiguredError(RuntimeError):
    """Raised when LiveKit credentials or packages are missing."""


def livekit_available() -> bool:
    try:
        import livekit.agents
        import livekit.plugins.openai
        import livekit.plugins.silero  # noqa: F401
    except ImportError:
        return False
    return True


def credentials_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return bool(settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret)


def describe_setup(settings: Settings | None = None) -> dict[str, Any]:
    """Human-readable integration status used by /health and the settings UI."""
    settings = settings or get_settings()
    return {
        "provider": "livekit",
        "credentials_configured": credentials_configured(settings),
        "python_package_installed": livekit_available(),
        "required_env": list(REQUIRED_ENV),
        "worker_command": "python -m app.voice.livekit_agent",
    }


def create_worker(settings: Settings | None = None):
    """Build a LiveKit Agents Worker for VoxBooking (requires livekit-agents)."""
    settings = settings or get_settings()
    if not credentials_configured(settings):
        raise LiveKitNotConfiguredError("LiveKit is not configured — set " + ", ".join(REQUIRED_ENV))
    if not livekit_available():
        raise LiveKitNotConfiguredError(
            "the 'livekit-agents' package is not installed; "
            "run `pip install 'livekit-agents[openai,silero,elevenlabs]'`"
        )

    from livekit import agents
    from livekit.agents import WorkerOptions, cli
    from livekit.plugins import elevenlabs, openai, silero

    app_settings = settings

    async def entrypoint(ctx: agents.JobContext) -> None:  # pragma: no cover - live service
        from app.ai.orchestrator import LLMOrchestrator
        from app.ai.tools import BookingToolRegistry
        from app.database.session import get_manager
        from app.models import Business
        from app.voice.conversation import ConversationStore

        manager = get_manager()
        db = manager.session_factory()
        try:
            business = db.query(Business).first()
            store = ConversationStore(db)
            session_id = f"lk_{ctx.room.name}"
            conversation = store.start_conversation(
                business_id=business.id,
                session_id=session_id,
                mode="live",
                provider="livekit",
                language=app_settings.default_language,
                channel="livekit",
            )
            LLMOrchestrator(
                settings=app_settings,
                tool_registry=BookingToolRegistry(db=db, conversation_id=conversation.id),
            )
            await ctx.connect()

            stt = openai.STT(model="whisper-1", language="multi")
            llm = openai.LLM(model=app_settings.openai_model)
            tts = (
                elevenlabs.TTS(api_key=app_settings.elevenlabs_api_key)
                if app_settings.elevenlabs_api_key
                else openai.TTS(voice="shimmer")
            )
            chat = agents.multimodal.MultimodalAgent(
                model=llm,
                vad=silero.VAD.load(),
                stt=stt,
                tts=tts,
            )
            chat.start(ctx.room)
        finally:
            db.close()

    return cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret,
        )
    )


if __name__ == "__main__":  # pragma: no cover - manual worker launch
    create_worker()
