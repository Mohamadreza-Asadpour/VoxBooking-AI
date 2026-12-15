"""Voice/AI tests: tool registry, demo orchestrator flows, LLM loop, providers."""

from datetime import timedelta

import pytest

from app.ai.llm import AssistantReply, ToolCall
from app.ai.orchestrator import DemoOrchestrator, LLMOrchestrator, TurnContext
from app.ai.tools import BookingToolRegistry
from app.schemas.reservations import CustomerInline, ReservationCreate

LETTERS = ["Ann", "Bob", "Cal", "Dot", "Eli", "Fox", "Gus", "Hal"]


def build_context(db, business, settings_row, dialog_state=None):
    return TurnContext(
        db=db,
        session_id="test-session",
        conversation_id="conv-test",
        business=business,
        settings_row=settings_row,
        dialog_state=dialog_state if dialog_state is not None else {},
    )


def friday_text(db, business):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(business.timezone)
    now = datetime.now(tz)
    days_ahead = (4 - now.weekday()) % 7
    return (now + timedelta(days=days_ahead or 7)).strftime("%A")


class TestToolRegistry:
    def test_unknown_tool(self, db_manager, settings):
        with db_manager.session_factory() as db:
            registry = BookingToolRegistry(db=db, settings=settings)
            result = registry.execute("not_a_tool", {})
            assert result["ok"] is False
            assert result["error"]["code"] == "unknown_tool"

    def test_hallucinated_arguments_rejected(self, db_manager, settings):
        with db_manager.session_factory() as db:
            registry = BookingToolRegistry(db=db, settings=settings)
            result = registry.execute(
                "check_availability",
                {
                    "date": "2026-12-18",
                    "party_size": 2,
                    "steal_data": True,
                },
            )
            assert result["ok"] is False
            assert result["error"]["code"] == "invalid_arguments"

    def test_destructive_requires_confirmation(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = __import__("app.booking.service", fromlist=["BookingService"]).BookingService(db, settings)
            reservation = service.create(
                ReservationCreate(
                    party_size=2,
                    reserved_at=friday_slot,
                    customer=CustomerInline(name="Guard Test", phone="+15557776666"),
                )
            )
            registry = BookingToolRegistry(db=db, settings=settings)
            result = registry.execute("cancel_reservation", {"reference": reservation.reference, "confirmed": False})
            assert result["ok"] is False
            assert "confirmation" in result["error"]["message"]

    def test_availability_and_hours_tools(self, db_manager, settings):
        with db_manager.session_factory() as db:
            registry = BookingToolRegistry(db=db, settings=settings)
            hours = registry.execute("get_business_hours", {})
            assert hours["ok"] and "monday" in hours["opening_hours"]
            policy = registry.execute("get_booking_policy", {})
            assert policy["ok"] and policy["policy"]["max_days_ahead"] >= 1

    def test_business_hours_answer_includes_days(self, db_manager, settings):
        with db_manager.session_factory() as db:
            registry = BookingToolRegistry(db=db, settings=settings)
            orchestrator = DemoOrchestrator(registry, settings)
            ctx = build_context(db, registry.business, registry._booking.get_business_settings(registry.business))
            result = orchestrator._answer_hours(ctx, "en")
            assert "Monday" in result.text and "Sunday" in result.text
            result_fa = orchestrator._answer_hours(ctx, "fa")
            assert "شنبه" in result_fa.text


class TestDemoOrchestratorEnglish:
    def flow(self, db_manager, settings):
        db_manager.create_all()
        session = db_manager.session_factory()
        registry = BookingToolRegistry(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        return (
            session,
            DemoOrchestrator(registry, settings),
            build_context(session, business, settings_row),
            friday_text(session, business),
        )

    def test_full_booking_flow(self, db_manager, settings):
        session, orchestrator, ctx, friday = self.flow(db_manager, settings)
        r1 = orchestrator.handle_turn(ctx, f"Hi, I'd like to book a table for four people on {friday} at 7 PM.")
        assert "available" in r1.text.lower()
        assert any(e["tool"] == "check_availability" for e in r1.tool_events)
        r2 = orchestrator.handle_turn(ctx, "My name is Alex Kim and my number is +15558889999")
        assert "confirm" in r2.text.lower()
        r3 = orchestrator.handle_turn(ctx, "Yes please book it")
        assert r3.booking_updates and r3.booking_updates[0]["action"] == "created"
        reference = r3.booking_updates[0]["reference"]
        assert r3.outcome_hint == "booking_created"
        from app.models import Reservation

        row = session.query(Reservation).filter(Reservation.reference == reference).first()
        assert row is not None and row.party_size == 4 and row.status == "confirmed"
        session.close()

    def test_unavailable_time_offers_alternatives(self, db_manager, settings, friday_slot):
        session = db_manager.session_factory()
        from app.ai.tools import BookingToolRegistry as R
        from app.booking.service import BookingService
        from app.schemas.reservations import CustomerInline
        from app.schemas.reservations import ReservationCreate as RC

        # Fill the 19:00 slot completely
        service = BookingService(session, settings)
        for index in range(6):
            service.create(
                RC(
                    party_size=1,
                    reserved_at=friday_slot,
                    customer=CustomerInline(name=LETTERS[index], phone=f"+15554000{index:04d}"),
                )
            )
        registry = R(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        orchestrator = DemoOrchestrator(registry, settings)
        ctx = build_context(session, business, settings_row)
        friday = friday_slot.strftime("%A")
        result = orchestrator.handle_turn(ctx, f"I want a table for 2 on {friday} at 7 PM")
        assert "fully booked" in result.text.lower() or "open" in result.text.lower()
        session.close()

    def test_modify_flow(self, db_manager, settings, friday_slot):
        session = db_manager.session_factory()
        from app.booking.service import BookingService
        from app.schemas.reservations import CustomerInline
        from app.schemas.reservations import ReservationCreate as RC

        reservation = BookingService(session, settings).create(
            RC(party_size=2, reserved_at=friday_slot, customer=CustomerInline(name="Mod Target", phone="+15556665555"))
        )
        registry = BookingToolRegistry(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        orchestrator = DemoOrchestrator(registry, settings)
        ctx = build_context(session, business, settings_row)
        r1 = orchestrator.handle_turn(ctx, "I need to change my reservation")
        assert "reference" in r1.text.lower()
        r2 = orchestrator.handle_turn(ctx, f"It is {reservation.reference}")
        assert "found it" in r2.text.lower()
        r3 = orchestrator.handle_turn(ctx, "Change it to 6 people")
        assert "confirm" in r3.text.lower()
        r4 = orchestrator.handle_turn(ctx, "yes, apply it")
        assert r4.booking_updates and r4.booking_updates[0]["action"] == "updated"
        assert reservation.party_size == 6
        session.close()


class TestDemoOrchestratorPersian:
    def test_persian_booking_flow_is_monolingual(self, db_manager, settings, friday_slot):
        session = db_manager.session_factory()
        registry = BookingToolRegistry(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        orchestrator = DemoOrchestrator(registry, settings)
        ctx = build_context(session, business, settings_row)
        friday = friday_slot.strftime("%A")

        r1 = orchestrator.handle_turn(ctx, "سلام، برای " + friday + " ساعت ۸ شب یه میز برای ۳ نفر میخوام رزرو کنم")
        assert r1.language == "fa"
        assert "ظرفیت" in r1.text or "نام" in r1.text or "میز" in r1.text
        orchestrator.handle_turn(ctx, "اسمم رضا محمدی و شماره‌ام ۰۹۱۲۳۴۵۶۷۸۹")
        r3 = orchestrator.handle_turn(ctx, "بله، رزرو کن")
        assert r3.language == "fa" and r3.booking_updates
        assert "کد رزرو" in r3.text
        session.close()

    def test_persian_cancel_flow(self, db_manager, settings, friday_slot):
        session = db_manager.session_factory()
        from app.booking.service import BookingService
        from app.schemas.reservations import CustomerInline
        from app.schemas.reservations import ReservationCreate as RC

        reservation = BookingService(session, settings).create(
            RC(party_size=2, reserved_at=friday_slot, customer=CustomerInline(name="لغو تست", phone="+15554443333"))
        )
        registry = BookingToolRegistry(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        orchestrator = DemoOrchestrator(registry, settings)
        ctx = build_context(session, business, settings_row)
        r1 = orchestrator.handle_turn(ctx, "می‌خوام رزروم رو لغو کنم")
        assert r1.language == "fa"
        r2 = orchestrator.handle_turn(ctx, f"کد رزرو {reservation.reference}")
        assert "تأیید" in r2.text
        r3 = orchestrator.handle_turn(ctx, "بله لغو شود")
        assert r3.booking_updates and r3.booking_updates[0]["status"] == "cancelled"
        from app.models import Reservation

        assert session.query(Reservation).get(reservation.id).status == "cancelled"
        session.close()


class TestLLMOrchestrator:
    def _make_orchestrator(self, session, settings, script):
        registry = BookingToolRegistry(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        ctx = build_context(session, business, settings_row)
        orchestrator = LLMOrchestrator(settings=settings, registry=registry, client=_ScriptedClient(script))
        return orchestrator, ctx

    def test_function_calling_loop_executes_tools(self, db_manager, settings, friday_slot):
        session = db_manager.session_factory()
        friday = friday_slot.strftime("%A")
        script = [
            AssistantReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        name="check_availability",
                        arguments={"date": friday_slot.date().isoformat(), "time": "19:00", "party_size": 2},
                    )
                ],
            ),
            AssistantReply(content="Good news — 7 PM is open. Shall I book it?"),
        ]
        orchestrator, ctx = self._make_orchestrator(session, settings, script)
        result = orchestrator.handle_turn(ctx, f"a table for 2 on {friday} at 7pm")
        assert "7 PM is open" in result.text
        assert result.tool_events and result.tool_events[0]["tool"] == "check_availability"
        assert result.tool_events[0]["result"]["ok"] is True
        session.close()

    def test_system_prompt_has_language_rule(self, db_manager, settings):
        session = db_manager.session_factory()
        orchestrator, ctx = self._make_orchestrator(session, settings, [])
        prompt = orchestrator.system_prompt(ctx, "fa")
        assert "Persian" in prompt and ctx.business.name in prompt
        session.close()

    def test_unconfirmed_tool_call_is_refused(self, db_manager, settings, friday_slot):
        session = db_manager.session_factory()
        script = [
            AssistantReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        name="create_reservation",
                        arguments={
                            "date": friday_slot.date().isoformat(),
                            "time": "19:00",
                            "party_size": 2,
                            "name": "Ghost",
                            "confirmed": False,
                        },
                    )
                ],
            ),
            AssistantReply(content="I need your confirmation first."),
        ]
        orchestrator, ctx = self._make_orchestrator(session, settings, script)
        result = orchestrator.handle_turn(ctx, "just book it without asking")
        assert result.tool_events[0]["result"]["ok"] is False
        from app.models import Reservation

        assert (
            session.query(Reservation)
            .filter(Reservation.customer_id.isnot(None), Reservation.source == "voice_ai")
            .count()
            == 0
        )
        session.close()


class _ScriptedClient:
    """Deterministic stand-in for OpenAIChatClient in tests (no network)."""

    def __init__(self, script: list[AssistantReply]) -> None:
        self.script = list(script)
        self.calls: list[dict] = []

    def chat(self, messages, *, tools=None, temperature=0.4, max_tokens=700):
        self.calls.append({"messages": messages, "tools": tools or []})
        return self.script.pop(0)


class TestProviderHonesty:
    def test_stt_not_configured_raises(self, settings):
        from app.voice.stt import ProviderNotConfiguredError, get_stt_provider

        provider = get_stt_provider(settings)
        assert provider.configured is False
        with pytest.raises(ProviderNotConfiguredError):
            provider.transcribe(b"\x00" * 800)

    def test_tts_resolution_is_honest(self, settings):
        from app.voice.tts import get_tts_provider

        assert get_tts_provider(settings) is None

    def test_openai_tts_with_mocked_http(self, settings, monkeypatch):
        from app.voice import tts as tts_module

        class FakeResponse:
            status_code = 200
            content = b"MP3DATA"

        def fake_post(url, **kwargs):
            assert "audio/speech" in url
            assert kwargs["json"]["input"] == "hello"
            return FakeResponse()

        monkeypatch.setattr(tts_module.httpx, "post", fake_post)
        settings.openai_api_key = "test-key"
        provider = tts_module.OpenAITTSProvider("test-key")
        result = provider.synthesize("hello")
        assert result.audio == b"MP3DATA" and result.provider == "openai"

    def test_realtime_not_configured(self, settings):
        from app.voice.realtime import ProviderNotConfiguredError, get_realtime_provider

        provider = get_realtime_provider(settings)
        assert provider.configured is False
        with pytest.raises(ProviderNotConfiguredError):
            provider.create_session_token(instructions="x")

    def test_livekit_setup_description(self, settings):
        from app.voice import livekit_agent

        description = livekit_agent.describe_setup(settings)
        assert description["credentials_configured"] is False
        assert "VOXBOOKING_LIVEKIT_URL" in description["required_env"]


class TestLanguageMirroring:
    def test_detect_and_respond_same_language(self, db_manager, settings):
        session = db_manager.session_factory()
        registry = BookingToolRegistry(db=session, settings=settings)
        business = registry.business
        settings_row = registry._booking.get_business_settings(business)
        orchestrator = DemoOrchestrator(registry, settings)
        ctx = build_context(session, business, settings_row)
        fa_hours = orchestrator.handle_turn(ctx, "ساعت کاری شما چیه؟")
        assert fa_hours.language == "fa"
        assert any("\u0600" <= ch <= "\u06ff" for ch in fa_hours.text)
        en_hours = orchestrator.handle_turn(ctx, "What are your opening hours?")
        assert en_hours.language == "en"
        assert "Monday" in en_hours.text
        session.close()
