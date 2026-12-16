"""Conversation orchestrators: the Demo brain and the live LLM brain.

Both brains drive the *same* BookingToolRegistry, so availability checks,
bookings, modifications and cancellations always execute real backend
services — regardless of which brain answers.

* ``DemoOrchestrator``  — deterministic bilingual state machine (no external
  API). Used automatically when no LLM credentials are configured.
* ``LLMOrchestrator``   — OpenAI function-calling loop with a business-aware
  system prompt and a hard confirmation rule for destructive tools.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from app.ai import nlu
from app.ai.faq import search_faq
from app.ai.llm import LLMError, OpenAIChatClient
from app.ai.templates import EN_TEXT, FA_TEXT
from app.ai.tools import BookingToolRegistry
from app.core.config import Settings
from app.core.logging import get_logger
from app.models import Business, BusinessSettings

logger = get_logger(__name__)

MAX_TOOL_ROUNDS = 6

WEEKDAY_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WEEKDAY_FA = ("دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه")
MONTH_EN = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
MONTH_FA = ("ژانویه", "فوریه", "مارس", "آپریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر")


# ---------------------------------------------------------------------------
# Turn plumbing
# ---------------------------------------------------------------------------
@dataclass
class TurnContext:
    """Per-turn context handed to an orchestrator."""

    db: Any
    session_id: str
    conversation_id: str
    business: Business
    settings_row: BusinessSettings
    dialog_state: dict = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)
    locale: str | None = None  # session-requested language (en|fa), may be None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.business.timezone)

    @property
    def greeting_language(self) -> str:
        """Language the conversation should start in."""
        if self.locale in ("en", "fa"):
            return self.locale
        return self.settings_row.default_language


@dataclass
class TurnResult:
    text: str
    language: str = "en"
    tool_events: list[dict] = field(default_factory=list)
    booking_updates: list[dict] = field(default_factory=list)
    outcome_hint: str | None = None
    customer_updates: dict | None = None
    state: str = "idle"
    # How this answer was produced: "online" (primary provider), "backup"
    # (secondary/tertiary provider) or "offline" (deterministic local engine).
    mode: str = "offline"
    provider: str | None = None


class ConversationOrchestrator:
    """Interface both brains implement."""

    mode: str = "demo"
    provider: str = "builtin"

    def greeting(self, ctx: TurnContext) -> TurnResult:  # pragma: no cover - interface
        raise NotImplementedError

    def handle_turn(self, ctx: TurnContext, user_text: str) -> TurnResult:  # pragma: no cover
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def fmt_time(value: time | datetime, language: str) -> str:
    if isinstance(value, datetime):
        value = value.time()
    if language == "fa":
        return _fa_digits(f"{value.hour:02d}:{value.minute:02d}")
    hour = ((value.hour + 11) % 12) + 1
    suffix = "AM" if value.hour < 12 else "PM"
    if value.minute:
        return f"{hour}:{value.minute:02d} {suffix}"
    return f"{hour}:00 {suffix}"


def _fa_digits(text: str) -> str:
    table = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    return text.translate(table)


def fmt_date(value: date, language: str) -> str:
    if language == "fa":
        return f"{WEEKDAY_FA[value.weekday()]} {_fa_digits(str(value.day))} {MONTH_FA[value.month - 1]} {_fa_digits(str(value.year))}"  # noqa: E501
    return f"{WEEKDAY_EN[value.weekday()]}, {MONTH_EN[value.month - 1]} {value.day}"


def fmt_slots(slots: list[dict], language: str, limit: int = 6) -> str:
    times = [slot["local_time"] for slot in slots if slot.get("available")][:limit]
    if not times:
        return ""
    if language == "fa":
        return "، ".join(_fa_digits(t) for t in times)
    return ", ".join(times)


# ---------------------------------------------------------------------------
# Demo orchestrator
# ---------------------------------------------------------------------------
class DemoOrchestrator(ConversationOrchestrator):
    """Deterministic bilingual booking state machine = the Offline Mode brain.

    Talks only through the tool registry — availability checks, booking
    creation, updates and cancellations all hit real services, and the caller
    can audit every tool event. Used when no provider is configured (or after
    every configured provider failed): the customer still gets real bookings,
    real FAQs and honest "I don't know" answers instead of an error page.
    """

    mode = "demo"
    provider = "builtin"

    def __init__(self, registry: BookingToolRegistry, settings: Settings | None = None) -> None:
        self.registry = registry
        self.settings = settings

    # ----------------------------------------------------------------- util
    def _t(self, language: str) -> dict[str, str]:
        return FA_TEXT if language == "fa" else EN_TEXT

    def greeting(self, ctx: TurnContext) -> TurnResult:
        language = ctx.greeting_language
        text = self._t(language)["greeting"].format(
            assistant=ctx.settings_row.assistant_name, business=ctx.business.name
        )
        ctx.dialog_state.setdefault("stage", "idle")
        return TurnResult(text=text, language=language, state="idle")

    # ------------------------------------------------------------ main entry
    def handle_turn(self, ctx: TurnContext, user_text: str) -> TurnResult:
        language = nlu.detect_language(user_text)
        state = ctx.dialog_state.get("stage", "idle")
        ctx.dialog_state.setdefault("booking", {})
        ctx.dialog_state["language"] = language

        router = {
            "idle": self._from_idle,
            "booking_collect": self._from_booking_collect,
            "booking_confirm": self._from_booking_confirm,
            "booking_alternatives": self._from_alternatives,
            "support_offer": self._from_support_offer,
            "support_confirm": self._from_support_confirm,
            "modify_find": self._from_modify_find,
            "modify_collect": self._from_modify_collect,
            "modify_confirm": self._from_modify_confirm,
            "cancel_find": self._from_cancel_find,
            "cancel_confirm": self._from_cancel_confirm,
        }
        handler = router.get(state, self._from_idle)
        result = handler(ctx, user_text, language)
        result.language = language
        result.state = ctx.dialog_state.get("stage", "idle")
        result.tool_events = self.registry.events()
        self.registry.clear_events()
        return result

    # ------------------------------------------------------------ idle state
    def _from_idle(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        intent = nlu.detect_intent(text, language)

        tracking = _extract_ticket_code(text)
        if tracking:
            return self._ticket_status(ctx, tracking, language)

        if intent == "booking":
            return self._start_booking(ctx, text, language)
        if intent == "support":
            ctx.dialog_state["stage"] = "support_offer"
            ctx.dialog_state["support_topic"] = text
            return TurnResult(text=t["ask_human"] if _wants_human(text) else t["support_confirm"].format(message=text))
        if intent == "ticket":
            return TurnResult(text=t["ticket_ask_reference"])
        if intent == "modify":
            ctx.dialog_state["stage"] = "modify_find"
            return TurnResult(text=t["modify_ask_reference"])
        if intent == "cancel":
            ctx.dialog_state["stage"] = "cancel_find"
            return TurnResult(text=t["cancel_ask_reference"])
        if intent == "hours":
            return self._answer_hours(ctx, language)
        if intent == "policy":
            return self._answer_policy(ctx, language)
        if intent == "availability":
            details = self._extract_details(ctx, text, language)
            if details.get("date") and details.get("party_size"):
                return self._check_and_continue(ctx, language, details)
            ctx.dialog_state.update(
                {"stage": "booking_collect", "intent": "booking", "booking": {k: v for k, v in details.items() if v}}
            )
            return TurnResult(text=t["ask_party_size"] if not details.get("party_size") else t["ask_date"])
        if intent == "goodbye":
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["goodbye"])
        if any(word in text.lower() for word in ("hello", "hi ", "hey", "سلام", "درود")) or text.lower().strip() in (
            "hi",
            "hello",
            "hey",
        ):
            return TurnResult(
                text=t["greeting"].format(assistant=ctx.settings_row.assistant_name, business=ctx.business.name)
            )
        # FAQ knowledge base — grounded answers only.
        faq = search_faq(text, language=language, registry=self.registry)
        if faq:
            return TurnResult(text=faq["answer"])
        # Honest unknown: offer the support ticket path, never invent facts.
        ctx.dialog_state["stage"] = "support_offer"
        ctx.dialog_state["support_topic"] = text
        return TurnResult(text=t["support_ask"])

    # ------------------------------------------------------ support / tickets
    def _from_support_offer(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        # Only a short, explicit "no" declines; a sentence that merely contains
        # a deny-word is treated as the ticket message itself.
        if nlu.is_denied_word(text, language) and not nlu.is_confirmed_word(text, language) and len(text.split()) <= 3:
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["support_denied"])
        message = (
            text.strip() if not nlu.is_bare_confirmation(text, language) else ctx.dialog_state.get("support_topic", "")
        )
        message = message or ctx.dialog_state.get("support_topic", "")
        if not message:
            return TurnResult(text=t["ask_human"])
        ctx.dialog_state["support_message"] = message
        ctx.dialog_state["stage"] = "support_confirm"
        return TurnResult(text=t["support_confirm"].format(message=message[:160]))

    def _from_support_confirm(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        if nlu.is_denied_word(text, language) and not nlu.is_confirmed_word(text, language) and len(text.split()) <= 3:
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["support_denied"])
        if not nlu.is_bare_confirmation(text, language):
            # Customer refined the message instead of confirming.
            ctx.dialog_state["support_message"] = text.strip()
            return TurnResult(text=t["support_confirm"].format(message=text.strip()[:160]))
        message = ctx.dialog_state.get("support_message") or ctx.dialog_state.get("support_topic") or text
        result = self.registry.execute(
            "create_support_ticket",
            {
                "subject": message[:120],
                "body": message,
                "language": language,
            },
        )
        ctx.dialog_state["stage"] = "idle"
        if not result.get("ok"):
            logger.warning("offline ticket creation failed: %s", result.get("error"))
            return TurnResult(text=t["support_failed"])
        tracking = result["ticket"]["tracking_code"]
        ctx.dialog_state["last_ticket"] = tracking
        return TurnResult(
            text=t["support_confirmed"].format(tracking_code=tracking),
            outcome_hint="support_ticket_created",
        )

    def _ticket_status(self, ctx: TurnContext, tracking: str, language: str) -> TurnResult:
        t = self._t(language)
        result = self.registry.execute("get_support_ticket", {"tracking_code": tracking})
        ctx.dialog_state["stage"] = "idle"
        if not result.get("ok"):
            return TurnResult(text=t["ticket_not_found"].format(tracking_code=tracking))
        raw_status = (result["ticket"]["status"] or "").replace("_", " ")
        status = _STATUS_LABELS_FA.get(result["ticket"]["status"], raw_status) if language == "fa" else raw_status
        return TurnResult(text=t["ticket_status"].format(tracking_code=tracking, status=status))

    # ------------------------------------------------------ booking helpers
    def _start_booking(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        details = self._extract_details(ctx, text, language)
        ctx.dialog_state["intent"] = "booking"
        ctx.dialog_state["stage"] = "booking_collect"
        booking = ctx.dialog_state.setdefault("booking", {})
        for key, value in details.items():
            if value is not None:
                booking[key] = value

        missing = self._missing_fields(booking)
        if not missing:
            return self._check_and_continue(ctx, language, booking)
        return TurnResult(text=t[f"ask_{missing[0]}"])

    def _extract_details(self, ctx: TurnContext, text: str, language: str) -> dict:
        now = datetime.now(ctx.tz)
        party = nlu.parse_party_size(text)
        day = nlu.parse_date_reference(text, tz=ctx.tz, now=now)
        wall = nlu.parse_time_reference(text)
        details: dict[str, Any] = {"party_size": party, "date": day, "time": wall}
        name = nlu.parse_name(text)
        if name and not any(word in text.lower() for word in ("reservation", "booking", "رزرو")):
            details["name"] = name
        phone, email = nlu.parse_contact(text)
        if phone:
            details["phone"] = phone
        if email:
            details["email"] = email
        return details

    @staticmethod
    def _missing_fields(booking: dict) -> list[str]:
        missing = []
        if not booking.get("party_size"):
            missing.append("party_size")
        if not booking.get("date"):
            missing.append("date")
        if not booking.get("time"):
            missing.append("time")
        return missing

    def _from_booking_collect(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        intent = nlu.detect_intent(text, language)
        if intent in ("cancel", "modify"):
            ctx.dialog_state["stage"] = "idle"
            return self._from_idle(ctx, text, language)

        booking = ctx.dialog_state.setdefault("booking", {})
        details = self._extract_details(ctx, text, language)

        if "name" not in booking:
            # Waiting for the customer's name (contact may arrive in one breath).
            # A bare yes/no is an answer to "shall I continue?", not a name.
            if nlu.is_denied_word(text, language) or nlu.is_confirmed_word(text, language):
                return TurnResult(text=t["ask_name_again"])
            name = details.get("name") or nlu.parse_name(text)
            if name:
                booking["name"] = name
                if details.get("phone"):
                    booking["phone"] = details["phone"]
                if details.get("email"):
                    booking["email"] = details["email"]
                if booking.get("phone") or booking.get("email"):
                    return self._present_summary(ctx, language)
                return TurnResult(text=t["ask_contact"])
            # No name in this utterance — but never discard factual details
            # the customer may have answered instead (date / time / party).
            for key in ("party_size", "date", "time"):
                if details.get(key) is not None:
                    booking[key] = details[key]
            missing = self._missing_fields(booking)
            if missing and missing[0] in ("party_size", "date", "time"):
                return TurnResult(text=t[f"ask_{missing[0]}"])
            return TurnResult(text=t["ask_name_retry"])

        if "phone" not in booking and "email" not in booking:
            phone, email = details.get("phone"), details.get("email")
            if not (phone or email):
                phone, email = nlu.parse_contact(text)
            if phone or email:
                if phone:
                    booking["phone"] = phone
                if email:
                    booking["email"] = email
                return self._present_summary(ctx, language)
            return TurnResult(text=t["ask_contact_retry"])

        # All collected (came from earlier turns) — re-check.
        return self._check_and_continue(ctx, language, booking)

    def _from_alternatives(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        booking = ctx.dialog_state["booking"]
        wall = nlu.parse_time_reference(text)
        if nlu.is_denied_word(text, language) and not wall:
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["cancelled_flow"])
        if wall is None:
            day = nlu.parse_date_reference(text, tz=ctx.tz)
            if day is not None:
                booking["date"] = day
                booking.pop("time", None)
            return TurnResult(text=t["ask_time"])
        booking["time"] = wall
        return self._check_and_continue(ctx, language, booking)

    def _check_and_continue(self, ctx: TurnContext, language: str, details: dict) -> TurnResult:
        t = self._t(language)
        booking = ctx.dialog_state.setdefault("booking", {})
        for key, value in details.items():
            if value is not None:
                booking[key] = value
        missing = self._missing_fields(booking)
        if missing:
            return TurnResult(text=t[f"ask_{missing[0]}"])

        day: date = booking["date"]
        wall: time = booking["time"]
        party = booking["party_size"]

        result = self.registry.execute(
            "check_availability",
            {
                "date": day.isoformat(),
                "time": f"{wall.hour:02d}:{wall.minute:02d}",
                "party_size": party,
            },
        )
        if not result.get("ok"):
            message = result.get("error", {}).get("message", "")
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["availability_error"].format(error=message))

        if result.get("available"):
            ctx.dialog_state["stage"] = "booking_collect"
            return TurnResult(
                text=t["slot_available"].format(
                    date=fmt_date(day, language),
                    time=fmt_time(wall, language),
                    party=_fa_digits(str(party)) if language == "fa" else party,
                )
            )
        alternatives = result.get("alternatives") or []
        if alternatives:
            ctx.dialog_state["stage"] = "booking_alternatives"
            ctx.dialog_state["proposed_slots"] = alternatives[:6]
            return TurnResult(
                text=t["slot_taken_propose"].format(
                    date=fmt_date(day, language),
                    slots=fmt_slots(alternatives, language),
                )
            )
        # Fully booked — find next availability.
        next_result = self.registry.execute(
            "find_next_available",
            {
                "party_size": party,
                "after_date": day.isoformat(),
                "after_time": f"{wall.hour:02d}:{wall.minute:02d}",
                "limit": 3,
            },
        )
        slots = next_result.get("slots") or []
        if not slots:
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["fully_booked"])
        ctx.dialog_state["stage"] = "booking_alternatives"
        ctx.dialog_state["proposed_slots"] = slots
        return TurnResult(text=t["fully_booked_propose"].format(slots=fmt_slots(slots, language)))

    def _present_summary(self, ctx: TurnContext, language: str) -> TurnResult:
        t = self._t(language)
        booking = ctx.dialog_state["booking"]
        day: date = booking["date"]
        wall: time = booking["time"]
        contact = booking.get("phone") or booking.get("email")
        ctx.dialog_state["stage"] = "booking_confirm"
        return TurnResult(
            text=t["confirm_summary"].format(
                party=_fa_digits(str(booking["party_size"])) if language == "fa" else booking["party_size"],
                date=fmt_date(day, language),
                time=fmt_time(wall, language),
                name=booking["name"],
                contact=contact,
            )
        )

    def _from_booking_confirm(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        booking = ctx.dialog_state["booking"]

        if nlu.is_denied_word(text, language):
            ctx.dialog_state["stage"] = "booking_collect"
            return TurnResult(text=t["confirm_denied"])
        if not nlu.is_confirmed_word(text, language):
            wall = nlu.parse_time_reference(text)
            if wall:
                booking["time"] = wall
            party = nlu.parse_party_size(text)
            if party:
                booking["party_size"] = party
            ctx.dialog_state["stage"] = "booking_confirm"
            return self._present_summary(ctx, language)

        day: date = booking["date"]
        wall: time = booking["time"]
        result = self.registry.execute(
            "create_reservation",
            {
                "date": day.isoformat(),
                "time": f"{wall.hour:02d}:{wall.minute:02d}",
                "party_size": booking["party_size"],
                "name": booking["name"],
                "phone": booking.get("phone"),
                "email": booking.get("email"),
                "language": language,
                "confirmed": True,
            },
        )
        if not result.get("ok"):
            error_code = result.get("error", {}).get("code")
            if error_code == "slot_unavailable":
                return self._check_and_continue(ctx, language, booking)
            if error_code == "duplicate_booking":
                ctx.dialog_state["stage"] = "idle"
                return TurnResult(text=t["duplicate"])
            logger.warning("demo booking failed: %s", result.get("error"))
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["booking_failed"])

        reservation = result["reservation"]
        reference = reservation["reference"]
        ctx.dialog_state["stage"] = "idle"
        ctx.dialog_state["last_reference"] = reference
        booking_result = TurnResult(
            text=t["booking_confirmed"].format(
                reference=reference,
                date=fmt_date(day, language),
                time=fmt_time(wall, language),
                party=_fa_digits(str(booking["party_size"])) if language == "fa" else booking["party_size"],
            ),
            booking_updates=[{"reference": reference, "status": "confirmed", "action": "created"}],
            outcome_hint="booking_created",
            customer_updates={
                "name": booking["name"],
                "phone": booking.get("phone"),
                "email": booking.get("email"),
                "language": language,
            },
        )
        return booking_result

    # --------------------------------------------------------- info answers
    def _answer_hours(self, ctx: TurnContext, language: str) -> TurnResult:
        t = self._t(language)
        result = self.registry.execute("get_business_hours", {})
        if not result.get("ok"):
            return TurnResult(text=t["availability_error"].format(error="hours unavailable"))
        lines = []
        order = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
        names = self._t(language)["day_names"].split(",")
        for index, key in enumerate(order):
            day_info = result["opening_hours"].get(key, {})
            if day_info.get("closed"):
                lines.append(f"• {names[index]}: {t['closed_label']}")
            else:
                hours = f"{day_info.get('open')}–{day_info.get('close')}"
                lines.append(f"• {names[index]}: {_fa_digits(hours) if language == 'fa' else hours}")
        return TurnResult(text=t["hours_intro"].format(tz=result["timezone"]) + "\n" + "\n".join(lines))

    def _answer_policy(self, ctx: TurnContext, language: str) -> TurnResult:
        t = self._t(language)
        result = self.registry.execute("get_booking_policy", {})
        if not result.get("ok"):
            return TurnResult(text=t["availability_error"].format(error="policy unavailable"))
        policy = result["policy"]
        digits = _fa_digits
        if language == "fa":
            return TurnResult(
                text=(
                    f"{t['policy_intro']}\n"
                    f"• {t['policy_party']}: {digits(str(policy['min_party_size']))}–{digits(str(policy['max_party_size']))} نفر\n"  # noqa: E501
                    f"• {t['policy_notice']}: {digits(str(policy['min_notice_minutes']))} دقیقه\n"
                    f"• {t['policy_horizon']}: {digits(str(policy['max_days_ahead']))} روز\n"
                    f"• {t['policy_cancel']}: {digits(str(policy['cancellation_cutoff_hours']))} ساعت"
                )
            )
        return TurnResult(
            text=(
                f"{t['policy_intro']}\n"
                f"• Party size: {policy['min_party_size']}–{policy['max_party_size']} guests\n"
                f"• Notice required: {policy['min_notice_minutes']} minutes\n"
                f"• Book up to: {policy['max_days_ahead']} days ahead\n"
                f"• Free cancellation: up to {policy['cancellation_cutoff_hours']} hours before"
            )
        )

    # -------------------------------------------------------- modify / cancel
    def _from_modify_find(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        reference = _extract_reference(text)
        if reference is None:
            name = nlu.parse_name(text)
            phone, email = nlu.parse_contact(text)
            if name and (phone or email):
                result = self.registry.execute(
                    "search_customer",
                    {
                        "name": name,
                        "phone": phone,
                        "email": email,
                    },
                )
                matches = result.get("matches") or []
                if matches:
                    ctx.dialog_state["stage"] = "idle"
                    return TurnResult(text=t["modify_need_reference"])
            return TurnResult(text=t["modify_ask_reference_retry"])
        result = self.registry.execute("get_reservation", {"reference": reference})
        if not result.get("ok"):
            return TurnResult(text=t["reference_not_found"].format(reference=reference))
        reservation = result["reservation"]
        if reservation["status"] == "cancelled":
            return TurnResult(text=t["already_cancelled"].format(reference=reference))
        ctx.dialog_state["modifying"] = {"reference": reference, "reservation": reservation}
        ctx.dialog_state["stage"] = "modify_collect"
        return TurnResult(
            text=t["modify_found"].format(
                reference=reference,
                date=_iso_date(reservation["reserved_at_utc"], language),
                time=_iso_time(reservation["reserved_at_utc"], language),
                party=_fa_digits(str(reservation["party_size"])) if language == "fa" else reservation["party_size"],
            )
        )

    def _from_modify_collect(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        modifying = ctx.dialog_state.get("modifying", {})
        wall = nlu.parse_time_reference(text)
        party = nlu.parse_party_size(text)
        day = nlu.parse_date_reference(text, tz=ctx.tz)
        if wall is None and party is None and day is None:
            return TurnResult(text=t["modify_what_retry"])
        modifying.setdefault("changes", {})
        if wall:
            modifying["changes"]["time"] = wall
        if party:
            modifying["changes"]["party_size"] = party
        if day:
            modifying["changes"]["date"] = day
        ctx.dialog_state["modifying"] = modifying
        ctx.dialog_state["stage"] = "modify_confirm"

        reservation = modifying["reservation"]
        new_time = modifying["changes"].get("time", _iso_time_obj(reservation["reserved_at_utc"]))
        new_party = modifying["changes"].get("party_size", reservation["party_size"])
        new_day = modifying["changes"].get("date", _iso_date_obj(reservation["reserved_at_utc"]))
        return TurnResult(
            text=t["modify_confirm_summary"].format(
                reference=modifying["reference"],
                date=fmt_date(new_day, language),
                time=fmt_time(new_time, language),
                party=_fa_digits(str(new_party)) if language == "fa" else new_party,
            )
        )

    def _from_modify_confirm(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        modifying = ctx.dialog_state.get("modifying", {})
        if nlu.is_denied_word(text, language):
            ctx.dialog_state["stage"] = "modify_collect"
            return TurnResult(text=t["confirm_denied"])
        if not nlu.is_confirmed_word(text, language):
            return self._from_modify_collect(ctx, text, language)

        changes = modifying.get("changes", {})
        payload: dict[str, Any] = {"reference": modifying["reference"], "confirmed": True}
        if "date" in changes:
            payload["date"] = changes["date"].isoformat()
        if "time" in changes:
            wall: time = changes["time"]
            payload["time"] = f"{wall.hour:02d}:{wall.minute:02d}"
        if "party_size" in changes:
            payload["party_size"] = changes["party_size"]
        result = self.registry.execute("update_reservation", payload)
        ctx.dialog_state["stage"] = "idle"
        if not result.get("ok"):
            code = result.get("error", {}).get("code")
            if code == "slot_unavailable":
                return TurnResult(text=t["modify_conflict"])
            return TurnResult(text=t["modify_failed"])
        reservation = result["reservation"]
        return TurnResult(
            text=t["modify_confirmed"].format(
                reference=reservation["reference"],
                date=_iso_date(reservation["reserved_at_utc"], language),
                time=_iso_time(reservation["reserved_at_utc"], language),
            ),
            booking_updates=[
                {"reference": reservation["reference"], "status": reservation["status"], "action": "updated"}
            ],
            outcome_hint="booking_modified",
        )

    def _from_cancel_find(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        reference = _extract_reference(text)
        if reference is None:
            return TurnResult(text=t["cancel_ask_reference_retry"])
        result = self.registry.execute("get_reservation", {"reference": reference})
        if not result.get("ok"):
            return TurnResult(text=t["reference_not_found"].format(reference=reference))
        reservation = result["reservation"]
        if reservation["status"] == "cancelled":
            return TurnResult(text=t["already_cancelled"].format(reference=reference))
        ctx.dialog_state["cancelling"] = {"reference": reference, "reservation": reservation}
        ctx.dialog_state["stage"] = "cancel_confirm"
        return TurnResult(
            text=t["cancel_confirm_summary"].format(
                reference=reference,
                date=_iso_date(reservation["reserved_at_utc"], language),
                time=_iso_time(reservation["reserved_at_utc"], language),
                party=_fa_digits(str(reservation["party_size"])) if language == "fa" else reservation["party_size"],
            )
        )

    def _from_cancel_confirm(self, ctx: TurnContext, text: str, language: str) -> TurnResult:
        t = self._t(language)
        cancelling = ctx.dialog_state.get("cancelling", {})
        if nlu.is_denied_word(text, language):
            ctx.dialog_state["stage"] = "idle"
            return TurnResult(text=t["cancel_kept"])
        if not nlu.is_confirmed_word(text, language):
            return TurnResult(
                text=t["cancel_confirm_summary"].format(
                    reference=cancelling["reference"],
                    date=_iso_date(cancelling["reservation"]["reserved_at_utc"], language),
                    time=_iso_time(cancelling["reservation"]["reserved_at_utc"], language),
                    party=cancelling["reservation"]["party_size"],
                )
            )
        result = self.registry.execute(
            "cancel_reservation",
            {
                "reference": cancelling["reference"],
                "confirmed": True,
                "reason": "cancelled via AI assistant",
            },
        )
        ctx.dialog_state["stage"] = "idle"
        if not result.get("ok"):
            return TurnResult(text=t["cancel_failed"])
        return TurnResult(
            text=t["cancel_confirmed"].format(reference=result["reservation"]["reference"]),
            booking_updates=[
                {"reference": result["reservation"]["reference"], "status": "cancelled", "action": "cancelled"}
            ],
            outcome_hint="booking_cancelled",
        )


# ---------------------------------------------------------------------------
# Live LLM orchestrator
# ---------------------------------------------------------------------------
class LLMOrchestrator(ConversationOrchestrator):
    """OpenAI function-calling orchestrator with business grounding."""

    mode = "live"
    provider = "openai"

    def __init__(
        self,
        *,
        settings: Settings,
        registry: BookingToolRegistry,
        client: OpenAIChatClient | None = None,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.client = client or OpenAIChatClient(settings=settings)

    def greeting(self, ctx: TurnContext) -> TurnResult:
        language = ctx.greeting_language
        text = (FA_TEXT if language == "fa" else EN_TEXT)["greeting"].format(
            assistant=ctx.settings_row.assistant_name, business=ctx.business.name
        )
        return TurnResult(text=text, language=language, state="idle")

    def system_prompt(self, ctx: TurnContext, language: str) -> str:
        now = datetime.now(ctx.tz)
        settings_row = ctx.settings_row
        hours = settings_row.opening_hours
        return (
            f"You are {settings_row.assistant_name}, the professional voice booking assistant "
            f"for {ctx.business.name} (a {ctx.business.industry}). Business timezone: "
            f"{ctx.business.timezone}. Current business-local date/time: {now:%A %Y-%m-%d %H:%M}.\n"
            f"Weekly opening hours (business-local): {hours}.\n"
            "RULES:\n"
            "1. Detect the customer's language. Reply in Persian (فارسی) when they write "
            "Persian, and in English when they write English. Never mix languages.\n"
            "2. Use the provided tools for ALL availability, booking, modification and "
            "cancellation actions. Never invent availability, prices or booking references.\n"
            "3. Before answering any informational question (hours, location, contact, policy), "
            "call search_faq. If it returns found=false, say honestly that you don't have that "
            "information and offer to send the question to the support team via "
            "create_support_ticket. Never invent facts.\n"
            "4. If the customer asks for a human, complains, or wants an unanswerable thing "
            "recorded, call create_support_ticket and give them the SUP tracking code.\n"
            "5. Collect missing booking details step by step: date, time, party size, name, then "
            "phone or email. Ask one question at a time.\n"
            "6. For create_reservation, update_reservation and cancel_reservation: set "
            "'confirmed' to true ONLY after the customer explicitly agrees to the exact "
            "details you read back to them.\n"
            "7. Never claim a booking succeeded unless the tool returned ok=true. Read the "
            "booking reference from the tool result.\n"
            "8. Keep spoken-style replies short (1–3 sentences), warm and professional.\n"
            f"9. Current customer language: {language}.\n"
        )

    def handle_turn(self, ctx: TurnContext, user_text: str) -> TurnResult:
        language = nlu.detect_language(user_text)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt(ctx, language)},
            *ctx.history[-12:],
            {"role": "user", "content": user_text},
        ]
        tool_events: list[dict] = []
        booking_updates: list[dict] = []
        final_text: str | None = None

        for _ in range(MAX_TOOL_ROUNDS):
            reply = self.client.chat(messages, tools=self.registry.to_openai_schema())
            if reply.tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": reply.content or "",
                        "tool_calls": [
                            {
                                "id": f"call_{index}",
                                "type": "function",
                                "function": {"name": call.name, "arguments": _dumps(call.arguments)},
                            }
                            for index, call in enumerate(reply.tool_calls)
                        ],
                    }
                )
                for index, call in enumerate(reply.tool_calls):
                    result = self.registry.execute(call.name, call.arguments)
                    tool_events.append({"tool": call.name, "arguments": call.arguments, "result": result})
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": f"call_{index}",
                            "content": _dumps(result),
                        }
                    )
                    if result.get("ok") and "reservation" in result:
                        booking_updates.append(
                            {
                                "reference": result["reservation"].get("reference"),
                                "status": result["reservation"].get("status"),
                                "action": call.name.split("_")[0],
                            }
                        )
                continue
            final_text = reply.content
            break

        if final_text is None:
            raise LLMError("LLM returned no final message after tool rounds")

        outcome_hint = None
        if booking_updates:
            last = booking_updates[-1]
            outcome_hint = {
                "created": "booking_created",
                "update": "booking_modified",
                "cancel": "booking_cancelled",
            }.get(last.get("action"))
        self.registry.clear_events()
        client_mode = getattr(self.client, "last_mode", "online")
        client_provider = getattr(self.client, "last_provider", None) or self.provider
        client_slot = getattr(self.client, "last_slot", None)
        provider_label = f"{client_provider}:{client_slot}" if client_slot else client_provider
        return TurnResult(
            text=final_text.strip(),
            language=language,
            tool_events=tool_events,
            booking_updates=booking_updates,
            outcome_hint=outcome_hint,
            mode=client_mode if client_mode in ("online", "backup") else "online",
            provider=provider_label,
        )


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
_STATUS_LABELS_FA = {
    "new": "جدید",
    "open": "باز",
    "in_progress": "در حال بررسی",
    "waiting_customer": "در انتظار پاسخ شما",
    "resolved": "حل شد",
    "closed": "بسته شد",
}


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _extract_reference(text: str) -> str | None:
    match = re.search(r"\bVX[-\s]?([2-9A-Z]{6}|[2-9a-z]{6})\b", text.upper())
    if match:
        return f"VX-{match.group(1)}"
    return None


def _extract_ticket_code(text: str) -> str | None:
    """Match support ticket tracking codes, e.g. ``SUP-2026-7K92XQ``."""
    match = re.search(r"\bSUP[-\s]?(20\d{2})[-\s]?([2-9A-Z]{6})\b", text.upper())
    if match:
        return f"SUP-{match.group(1)}-{match.group(2)}"
    return None


_HUMAN_WORDS = (
    "human", "operator", "agent", "manager", "someone", "person",
    "انسان", "اپراتور", "کارشناس", "مدیر", "مسئول",
)


def _wants_human(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in _HUMAN_WORDS)


def _iso_date(iso: str, language: str) -> str:
    return fmt_date(_iso_date_obj(iso), language)


def _iso_time(iso: str, language: str) -> str:
    return fmt_time(_iso_time_obj(iso), language)


def _iso_date_obj(iso: str) -> date:
    return datetime.fromisoformat(iso).date()


def _iso_time_obj(iso: str) -> time:
    return datetime.fromisoformat(iso).time()


def get_orchestrator(
    *,
    mode: str,
    settings: Settings,
    registry: BookingToolRegistry,
) -> DemoOrchestrator | LLMOrchestrator:
    if mode == "live" and settings.openai_api_key:
        return LLMOrchestrator(settings=settings, registry=registry)
    return DemoOrchestrator(registry=registry, settings=settings)


__all__ = [
    "ConversationOrchestrator",
    "DemoOrchestrator",
    "LLMOrchestrator",
    "TurnContext",
    "TurnResult",
    "fmt_date",
    "fmt_slots",
    "fmt_time",
    "get_orchestrator",
]
