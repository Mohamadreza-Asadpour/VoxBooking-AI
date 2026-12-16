"""Support ticket endpoints — customer-facing and staff dashboards.

Trust levels:
* **Customer** (no auth beyond a valid chat session or contact verification):
  ``POST /support/tickets`` (create) and lookup by tracking code with contact
  verification. Internal agent notes are never included in customer views.
* **Staff** (``require_staff``: admin or agent token): list/search, staff
  detail, status/priority/assignment updates, replies and internal notes.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_staff
from app.core.logging import get_logger
from app.core.security import AuthorizationError, NotFoundError
from app.models import Business
from app.schemas.common import Page
from app.schemas.support import TicketCreate, TicketReplyRequest, TicketUpdate
from app.services.support import SupportService

logger = get_logger(__name__)

router = APIRouter(prefix="/support", tags=["support"])


def _business(db: Session) -> Business:
    business = db.query(Business).order_by(Business.created_at).first()
    if business is None:  # pragma: no cover — seed guarantees a business
        raise NotFoundError("no business configured", code="business_not_configured")
    return business


# ---------------------------------------------------------------------------
# Customer endpoints
# ---------------------------------------------------------------------------
@router.post("/tickets", status_code=201)
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Create a ticket from the chatbot, voice assistant or any API client."""
    service = SupportService(db, _business(db))
    ticket = service.create_ticket(payload)
    return {
        "ok": True,
        "tracking_code": ticket.tracking_code,
        "status": ticket.status,
        "message": "Ticket created.",
    }


@router.get("/tickets/{tracking_code}")
def customer_ticket_lookup(
    tracking_code: str,
    contact: str | None = Query(default=None, max_length=255, description="email or phone used for the ticket"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Customer status check by tracking code.

    When the ticket is linked to a customer, the caller must present the
    matching email **or** phone — a tracking code alone is not enough.
    """
    service = SupportService(db, _business(db))
    ticket = service.get_by_tracking(tracking_code)
    if ticket is None:
        raise NotFoundError("no ticket with that tracking code", code="ticket_not_found")

    if ticket.customer_id is not None:
        customer = ticket.customer
        needle = (contact or "").strip().lower()
        needle_digits = _digits(needle)
        stored_phone_digits = _digits(customer.phone)
        matches = bool(needle) and needle in {
            (customer.email or "").strip().lower(),
            (customer.phone or "").strip().lower(),
        }
        if not matches and needle_digits and needle_digits == stored_phone_digits:
            matches = True
        if not matches:
            raise AuthorizationError(
                "this ticket requires the email or phone number used when it was created",
                code="ticket_verification_required",
            )
    return {"ok": True, "ticket": service.customer_view(ticket)}


def _digits(value: str | None) -> str:
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return "".join(ch for ch in (value or "").translate(table) if ch.isdigit())


# ---------------------------------------------------------------------------
# Staff endpoints (admin / agent)
# ---------------------------------------------------------------------------
@router.get("/tickets")
def list_tickets(
    status: str | None = Query(default=None, max_length=24),
    priority: str | None = Query(default=None, max_length=12),
    category: str | None = Query(default=None, max_length=24),
    search: str | None = Query(default=None, max_length=200),
    assigned_agent_id: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: dict = Depends(require_staff),
) -> Page[dict[str, Any]]:
    service = SupportService(db, _business(db))
    result = service.list_tickets(
        status=status,
        priority=priority,
        category=category,
        search=search,
        assigned_agent_id=assigned_agent_id,
        page=page,
        page_size=page_size,
    )
    items = [service.staff_view(t) for t in result["items"]]
    return Page.build(items, result["total"], result["page"], result["page_size"])


@router.get("/tickets/id/{ticket_id}")
def staff_ticket_detail(
    ticket_id: str,
    db: Session = Depends(get_db),
    _: dict = Depends(require_staff),
) -> dict[str, Any]:
    service = SupportService(db, _business(db))
    ticket = service.get_by_id(ticket_id)
    if ticket is None:
        raise NotFoundError("ticket not found", code="ticket_not_found")
    return {"ok": True, "ticket": service.staff_view(ticket)}


@router.patch("/tickets/{ticket_id}")
def staff_update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
    staff: dict = Depends(require_staff),
) -> dict[str, Any]:
    service = SupportService(db, _business(db))
    ticket = service.get_by_id(ticket_id)
    if ticket is None:
        raise NotFoundError("ticket not found", code="ticket_not_found")
    service.update_ticket(
        ticket,
        status=payload.status,
        priority=payload.priority,
        category=payload.category,
        assigned_agent_id=payload.assigned_agent_id,
        actor=str(staff.get("role", "staff")),
    )
    return {"ok": True, "ticket": service.staff_view(ticket)}


@router.post("/tickets/{ticket_id}/messages", status_code=201)
def staff_reply_ticket(
    ticket_id: str,
    payload: TicketReplyRequest,
    db: Session = Depends(get_db),
    staff: dict = Depends(require_staff),
) -> dict[str, Any]:
    service = SupportService(db, _business(db))
    ticket = service.get_by_id(ticket_id)
    if ticket is None:
        raise NotFoundError("ticket not found", code="ticket_not_found")
    message = service.add_message(
        ticket,
        author_type="agent",
        author_name=str(staff.get("role", "staff")),
        body=payload.body,
        is_internal_note=payload.is_internal_note,
    )
    return {
        "ok": True,
        "message_id": message.id,
        "is_internal_note": message.is_internal_note,
        "ticket": service.staff_view(ticket),
    }


@router.get("/stats")
def support_stats(db: Session = Depends(get_db), _: dict = Depends(require_staff)) -> dict[str, Any]:
    service = SupportService(db, _business(db))
    return service.stats()


__all__ = ["router"]
