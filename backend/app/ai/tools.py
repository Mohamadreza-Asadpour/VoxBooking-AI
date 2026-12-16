"""AI function-calling tool registry.

Every tool wraps *validated backend services* — the LLM never touches the
database directly. Tools return structured ``{"ok": ..., ...}`` payloads so
identical results serve the LLM loop, the WebSocket UI and the audit trail.

Destructive operations (create/update/cancel) require an explicit
``confirmed=True`` argument that the orchestrator sets only after the customer
verbalises confirmation — a hard guard against unconfirmed mutations.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from app.booking.service import BookingService
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.security import AppError
from app.database.base import utcnow
from app.models import Business
from app.schemas.reservations import CustomerInline, ReservationCreate, ReservationUpdate

logger = get_logger(__name__)


class ToolError(Exception):
    """Raised inside tool handlers; converted to an ok=False payload."""


@dataclass
class ToolSpec:
    """Definition of one callable AI tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    destructive: bool = False


# ---------------------------------------------------------------------------
# Argument models (extra="forbid" so hallucinated arguments are rejected)
# ---------------------------------------------------------------------------
class CheckAvailabilityArgs(BaseModel):
    model_config = {"extra": "forbid"}
    date: str = Field(description="Business-local date, YYYY-MM-DD")
    time: str | None = Field(default=None, description="Business-local time, HH:MM (24h)")
    party_size: int = Field(ge=1, le=40)
    duration_minutes: int | None = Field(default=None, ge=15, le=480)


class FindNextAvailableArgs(BaseModel):
    model_config = {"extra": "forbid"}
    party_size: int = Field(ge=1, le=40)
    after_date: str | None = None
    after_time: str | None = None
    limit: int = Field(default=4, ge=1, le=10)


class CreateReservationArgs(BaseModel):
    model_config = {"extra": "forbid"}
    date: str = Field(description="YYYY-MM-DD business-local")
    time: str = Field(description="HH:MM business-local (24h)")
    party_size: int = Field(ge=1, le=40)
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = None
    email: str | None = None
    occasion: str | None = Field(default=None, max_length=80)
    special_requests: str | None = Field(default=None, max_length=500)
    confirmed: bool = Field(default=False, description="true only after the customer confirms")
    language: str | None = Field(default=None, max_length=8)


class GetReservationArgs(BaseModel):
    model_config = {"extra": "forbid"}
    reference: str | None = None
    reservation_id: str | None = None


class UpdateReservationArgs(BaseModel):
    model_config = {"extra": "forbid"}
    reference: str
    date: str | None = None
    time: str | None = None
    party_size: int | None = Field(default=None, ge=1, le=40)
    special_requests: str | None = Field(default=None, max_length=500)
    confirmed: bool = Field(default=False, description="true only after the customer confirms")


class CancelReservationArgs(BaseModel):
    model_config = {"extra": "forbid"}
    reference: str
    reason: str | None = Field(default=None, max_length=300)
    confirmed: bool = Field(default=False, description="true only after the customer confirms")


class SearchCustomerArgs(BaseModel):
    model_config = {"extra": "forbid"}
    name: str | None = None
    phone: str | None = None
    email: str | None = None


class CreateCustomerArgs(BaseModel):
    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = None
    email: str | None = None
    preferred_language: str | None = Field(default=None, max_length=8)
    vip: bool = False


class GetBusinessHoursArgs(BaseModel):
    model_config = {"extra": "forbid"}


class GetBookingPolicyArgs(BaseModel):
    model_config = {"extra": "forbid"}


class SearchFAQArgs(BaseModel):
    model_config = {"extra": "forbid"}
    query: str = Field(min_length=1, max_length=500)
    language: str | None = Field(default=None, description="'en' or 'fa'")


class CreateSupportTicketArgs(BaseModel):
    model_config = {"extra": "forbid"}
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)
    language: str | None = Field(default=None, max_length=8)
    priority: str | None = Field(default=None, description="low|normal|high|urgent")
    category: str | None = Field(default=None, description="booking|question|complaint|feedback|other")


class GetSupportTicketArgs(BaseModel):
    model_config = {"extra": "forbid"}
    tracking_code: str = Field(min_length=6, max_length=24)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
class BookingToolRegistry:
    """Resolves and executes the booking tools against real services."""

    def __init__(
        self,
        *,
        db: Any,
        conversation_id: str | None = None,
        business: Business | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.conversation_id = conversation_id
        self._business = business
        self._booking = BookingService(db, self.settings)
        self._events: list[dict[str, Any]] = []
        self._specs: dict[str, ToolSpec] = {s.name: s for s in self._build_specs()}

    # ---------------------------------------------------------------- public
    @property
    def business(self) -> Business:
        if self._business is None:
            self._business = self._booking.get_business()
        return self._business

    def events(self) -> list[dict[str, Any]]:
        """Tool call events from this session (for UI transparency)."""
        return list(self._events)

    def clear_events(self) -> None:
        self._events.clear()

    def names(self) -> list[str]:
        return list(self._specs)

    def to_openai_schema(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters,
                },
            }
            for spec in self._specs.values()
        ]

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        spec = self._specs.get(name)
        if spec is None:
            return {"ok": False, "error": {"code": "unknown_tool", "message": f"{name} is not a tool"}}
        try:
            result = spec.handler(arguments or {})
        except AppError as exc:
            result = {"ok": False, "error": {"code": exc.code, "message": exc.message}}
        except ToolError as exc:
            result = {"ok": False, "error": {"code": "tool_error", "message": str(exc)}}
        except PydanticValidationError as exc:
            first = exc.errors()[0] if exc.errors() else {}
            message = f"{first.get('loc', ('arguments',))}: {first.get('msg', 'invalid arguments')}"
            result = {"ok": False, "error": {"code": "invalid_arguments", "message": message}}
        except Exception:
            logger.exception("tool %s crashed", name)
            result = {"ok": False, "error": {"code": "internal_error", "message": "tool crashed"}}
        self._events.append({"tool": name, "arguments": arguments, "result": result})
        return result

    # ---------------------------------------------------------------- specs
    def _build_specs(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name="check_availability",
                description="Check bookable slots for a business-local date and optional time.",
                parameters={
                    "type": "object",
                    "properties": {
                        "date": {"type": "string", "description": "YYYY-MM-DD"},
                        "time": {"type": "string", "description": "HH:MM 24h, optional"},
                        "party_size": {"type": "integer", "minimum": 1, "maximum": 40},
                        "duration_minutes": {"type": "integer", "minimum": 15, "maximum": 480},
                    },
                    "required": ["date", "party_size"],
                    "additionalProperties": False,
                },
                handler=self._check_availability,
            ),
            ToolSpec(
                name="find_next_available",
                description="Find the next bookable slots for a party size.",
                parameters={
                    "type": "object",
                    "properties": {
                        "party_size": {"type": "integer", "minimum": 1, "maximum": 40},
                        "after_date": {"type": "string", "description": "YYYY-MM-DD"},
                        "after_time": {"type": "string", "description": "HH:MM"},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                    },
                    "required": ["party_size"],
                    "additionalProperties": False,
                },
                handler=self._find_next_available,
            ),
            ToolSpec(
                name="create_reservation",
                description=(
                    "Create a confirmed reservation. Only call with confirmed=true after the customer verbally agrees."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "date": {"type": "string"},
                        "time": {"type": "string"},
                        "party_size": {"type": "integer", "minimum": 1},
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                        "email": {"type": "string"},
                        "occasion": {"type": "string"},
                        "special_requests": {"type": "string"},
                        "confirmed": {"type": "boolean"},
                        "language": {"type": "string"},
                    },
                    "required": ["date", "time", "party_size", "name"],
                    "additionalProperties": False,
                },
                handler=self._create_reservation,
                destructive=True,
            ),
            ToolSpec(
                name="get_reservation",
                description="Fetch one reservation by booking reference.",
                parameters={
                    "type": "object",
                    "properties": {
                        "reference": {"type": "string"},
                        "reservation_id": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
                handler=self._get_reservation,
            ),
            ToolSpec(
                name="update_reservation",
                description=(
                    "Modify an existing reservation (time/party/notes). Only call with "
                    "confirmed=true after the customer agrees."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "reference": {"type": "string"},
                        "date": {"type": "string"},
                        "time": {"type": "string"},
                        "party_size": {"type": "integer", "minimum": 1},
                        "special_requests": {"type": "string"},
                        "confirmed": {"type": "boolean"},
                    },
                    "required": ["reference"],
                    "additionalProperties": False,
                },
                handler=self._update_reservation,
                destructive=True,
            ),
            ToolSpec(
                name="cancel_reservation",
                description="Cancel a reservation. Only call with confirmed=true.",
                parameters={
                    "type": "object",
                    "properties": {
                        "reference": {"type": "string"},
                        "reason": {"type": "string"},
                        "confirmed": {"type": "boolean"},
                    },
                    "required": ["reference"],
                    "additionalProperties": False,
                },
                handler=self._cancel_reservation,
                destructive=True,
            ),
            ToolSpec(
                name="search_customer",
                description="Search customers by name, phone or email.",
                parameters={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                        "email": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
                handler=self._search_customer,
            ),
            ToolSpec(
                name="create_customer",
                description="Create a CRM customer profile.",
                parameters={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                        "email": {"type": "string"},
                        "preferred_language": {"type": "string"},
                        "vip": {"type": "boolean"},
                    },
                    "required": ["name"],
                    "additionalProperties": False,
                },
                handler=self._create_customer,
            ),
            ToolSpec(
                name="get_business_hours",
                description="Return the weekly opening hours.",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                handler=self._get_business_hours,
            ),
            ToolSpec(
                name="get_booking_policy",
                description="Return booking policy rules (notice, party size, horizon).",
                parameters={"type": "object", "properties": {}, "additionalProperties": False},
                handler=self._get_booking_policy,
            ),
            ToolSpec(
                name="search_faq",
                description=(
                    "Search the local FAQ knowledge base (hours, location, contact, policy). "
                    "Use BEFORE answering any informational question; returns answer=None when unknown."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "The customer's question, verbatim."},
                        "language": {"type": "string", "enum": ["en", "fa"]},
                    },
                    "required": ["query"],
                    "additionalProperties": False,
                },
                handler=self._search_faq,
            ),
            ToolSpec(
                name="create_support_ticket",
                description=(
                    "Create a support ticket for the human team (complaint, unanswerable question, "
                    "human handoff). Returns a SUP tracking code to give the customer."
                ),
                parameters={
                    "type": "object",
                    "properties": {
                        "subject": {"type": "string", "max_length": 200},
                        "body": {"type": "string", "description": "Full customer message/request."},
                        "language": {"type": "string", "enum": ["en", "fa"]},
                        "priority": {"type": "string", "enum": ["low", "normal", "high", "urgent"]},
                        "category": {
                            "type": "string",
                            "enum": ["booking", "question", "complaint", "feedback", "other"],
                        },
                    },
                    "required": ["subject", "body"],
                    "additionalProperties": False,
                },
                handler=self._create_support_ticket,
            ),
            ToolSpec(
                name="get_support_ticket",
                description=(
                    "Status check for an existing support ticket by its SUP tracking code. "
                    "Returns status only — no internal notes."
                ),
                parameters={
                    "type": "object",
                    "properties": {"tracking_code": {"type": "string"}},
                    "required": ["tracking_code"],
                    "additionalProperties": False,
                },
                handler=self._get_support_ticket,
            ),
        ]

    # -------------------------------------------------------------- handlers
    def _require_confirmed(self, args: dict[str, Any], action: str) -> None:
        if not args.get("confirmed"):
            raise ToolError(
                f"{action} requires explicit customer confirmation (set confirmed=true only after the customer agrees)"
            )

    def _resolve_day_time(self, day_s: str, time_s: str | None) -> tuple[date, datetime]:
        from app.booking.availability import combine_day_time, resolve_day

        business = self.business
        day = resolve_day(day_s, business.timezone)
        hhmm = time_s or "19:00"
        hour_s, minute_s = hhmm.split(":")[:2]
        return day, combine_day_time(day, f"{int(hour_s):02d}:{int(minute_s):02d}", business.timezone)

    def _check_availability(self, args: dict[str, Any]) -> dict[str, Any]:
        data = CheckAvailabilityArgs(**args)
        day, _ = self._resolve_day_time(data.date, data.time)
        response = self._booking.availability(
            day=day,
            party_size=data.party_size,
            duration_minutes=data.duration_minutes,
        )
        slots = [slot.model_dump(mode="json") for slot in response.slots]
        if data.time:
            target = f"{int(data.time.split(':')[0]):02d}:{data.time.split(':')[1]}"
            matched = next((slot for slot in slots if slot["local_time"] == target), None)
            if matched is None:
                available = [slot for slot in slots if slot["available"]]
                return {
                    "ok": True,
                    "date": response.date,
                    "requested_time": target,
                    "available": False,
                    "reason": "no bookable slot at the requested time (outside hours or closed)",
                    "alternatives": available[:6],
                }
            return {
                "ok": True,
                "date": response.date,
                "requested_time": target,
                "available": matched["available"],
                "remaining_capacity": matched["remaining_capacity"],
                "reason": matched.get("reason"),
                "alternatives": [s for s in slots if s["available"]][:4],
            }
        available = [slot for slot in slots if slot["available"]]
        return {
            "ok": True,
            "date": response.date,
            "available_count": len(available),
            "slots": slots,
        }

    def _find_next_available(self, args: dict[str, Any]) -> dict[str, Any]:
        data = FindNextAvailableArgs(**args)
        start = utcnow()
        if data.after_date or data.after_time:
            _, start = self._resolve_day_time(
                data.after_date or utcnow().date().isoformat(), data.after_time or "00:00"
            )
        slots = self._booking.next_available_slots(start_utc=start, party_size=data.party_size, limit=data.limit)
        return {"ok": True, "party_size": data.party_size, "slots": slots}

    def _create_reservation(self, args: dict[str, Any]) -> dict[str, Any]:
        data = CreateReservationArgs(**args)
        self._require_confirmed(args, "create_reservation")
        _, start_utc = self._resolve_day_time(data.date, data.time)
        command = ReservationCreate(
            party_size=data.party_size,
            reserved_at=start_utc,
            customer=CustomerInline(
                name=data.name, phone=data.phone, email=data.email, preferred_language=data.language
            ),
            occasion=data.occasion,
            special_requests=data.special_requests,
            source="voice_ai",
            conversation_id=self.conversation_id,
            status="confirmed",
        )
        reservation = self._booking.create(command, actor="ai")
        return {
            "ok": True,
            "reservation": {
                "reference": reservation.reference,
                "party_size": reservation.party_size,
                "reserved_at_utc": reservation.reserved_at.isoformat(),
                "duration_minutes": reservation.duration_minutes,
                "status": reservation.status,
            },
        }

    def _get_reservation(self, args: dict[str, Any]) -> dict[str, Any]:
        data = GetReservationArgs(**args)
        if not (data.reference or data.reservation_id):
            raise ToolError("provide a booking reference")
        reservation = (
            self._booking.get_by_reference(data.reference) if data.reference else self._booking.get(data.reservation_id)
        )
        customer = reservation.customer
        return {
            "ok": True,
            "reservation": {
                "reference": reservation.reference,
                "party_size": reservation.party_size,
                "reserved_at_utc": reservation.reserved_at.isoformat(),
                "duration_minutes": reservation.duration_minutes,
                "status": reservation.status,
                "customer_name": customer.name if customer else None,
                "special_requests": reservation.special_requests,
            },
        }

    def _update_reservation(self, args: dict[str, Any]) -> dict[str, Any]:
        data = UpdateReservationArgs(**args)
        self._require_confirmed(args, "update_reservation")
        fields = ReservationUpdate(
            party_size=data.party_size,
            special_requests=data.special_requests,
            confirmed=True,
        )
        if data.date or data.time:
            _, start_utc = self._resolve_day_time(data.date or utcnow().date().isoformat(), data.time or "19:00")
            fields.reserved_at = start_utc
        reservation = self._booking.update(self._booking.get_by_reference(data.reference).id, fields, actor="ai")
        return {
            "ok": True,
            "reservation": {
                "reference": reservation.reference,
                "party_size": reservation.party_size,
                "reserved_at_utc": reservation.reserved_at.isoformat(),
                "status": reservation.status,
            },
        }

    def _cancel_reservation(self, args: dict[str, Any]) -> dict[str, Any]:
        data = CancelReservationArgs(**args)
        self._require_confirmed(args, "cancel_reservation")
        reservation = self._booking.get_by_reference(data.reference)
        cancelled = self._booking.cancel(reservation.id, reason=data.reason, actor="ai")
        return {
            "ok": True,
            "reservation": {
                "reference": cancelled.reference,
                "status": cancelled.status,
                "cancelled_at_utc": cancelled.cancelled_at.isoformat() if cancelled.cancelled_at else None,
            },
        }

    def _search_customer(self, args: dict[str, Any]) -> dict[str, Any]:
        data = SearchCustomerArgs(**args)
        from app.services.customers import CustomerService

        matches = CustomerService(self.db, self.settings).search_candidates(
            business_id=self.business.id, name=data.name, phone=data.phone, email=data.email
        )
        return {
            "ok": True,
            "matches": [
                {
                    "id": c.id,
                    "name": c.name,
                    "phone": c.phone,
                    "email": c.email,
                    "vip": c.vip,
                }
                for c in matches
            ],
        }

    def _create_customer(self, args: dict[str, Any]) -> dict[str, Any]:
        data = CreateCustomerArgs(**args)
        from app.services.customers import CustomerService

        customer = CustomerService(self.db, self.settings).create(
            business_id=self.business.id,
            name=data.name,
            phone=data.phone,
            email=data.email,
            preferred_language=data.preferred_language or self.settings.default_language,
            vip=data.vip,
        )
        return {"ok": True, "customer": {"id": customer.id, "name": customer.name}}

    def _get_business_hours(self, args: dict[str, Any]) -> dict[str, Any]:
        settings_row = self._booking.get_business_settings(self.business)
        return {
            "ok": True,
            "timezone": self.business.timezone,
            "opening_hours": settings_row.opening_hours,
        }

    def _get_booking_policy(self, args: dict[str, Any]) -> dict[str, Any]:
        settings_row = self._booking.get_business_settings(self.business)
        return {
            "ok": True,
            "policy": {
                "min_party_size": settings_row.min_party_size,
                "max_party_size": settings_row.max_party_size,
                "max_days_ahead": settings_row.max_days_ahead,
                "min_notice_minutes": settings_row.min_notice_minutes,
                "cancellation_cutoff_hours": settings_row.cancellation_cutoff_hours,
                "slot_interval_minutes": settings_row.slot_interval_minutes,
                "default_duration_minutes": settings_row.default_duration_minutes,
            },
        }

    # ------------------------------------------------------- support tools --
    def _search_faq(self, args: dict[str, Any]) -> dict[str, Any]:
        data = SearchFAQArgs(**args)
        from app.ai.faq import search_faq

        match = search_faq(data.query, language=data.language, registry=self)
        if match is None:
            return {"ok": True, "found": False, "answer": None,
                    "message": "no FAQ entry matched — do not invent an answer; offer a support ticket"}
        return {"ok": True, "found": True, **match}

    def _create_support_ticket(self, args: dict[str, Any]) -> dict[str, Any]:
        data = CreateSupportTicketArgs(**args)
        from app.models.support import TicketCategory, TicketPriority
        from app.schemas.support import TicketCreate
        from app.services.support import SupportService

        body = data.body.strip()
        ticket = SupportService(self.db, self.business).create_ticket(
            TicketCreate(
                subject=(data.subject.strip() or body[:80])[:200],
                body=body,
                language=data.language or "en",
                priority=data.priority or TicketPriority.NORMAL,
                category=data.category or TicketCategory.OTHER,
                created_via="ai_assistant",
            )
        )
        return {
            "ok": True,
            "ticket": {
                "tracking_code": ticket.tracking_code,
                "status": ticket.status,
                "priority": ticket.priority,
            },
        }

    def _get_support_ticket(self, args: dict[str, Any]) -> dict[str, Any]:
        data = GetSupportTicketArgs(**args)
        from app.services.support import SupportService

        ticket = SupportService(self.db, self.business).get_by_tracking(data.tracking_code)
        if ticket is None:
            return {"ok": False, "error": {"code": "ticket_not_found", "message": "no ticket with that code"}}
        return {
            "ok": True,
            "ticket": {"tracking_code": ticket.tracking_code, "status": ticket.status},
        }
