"""Support ticket service: creation, search, threads, status lifecycle.

Privacy model:
* Customer-facing views (``customer_view`` / tracking-code lookup) never
  expose internal agent notes or staff bookkeeping.
* Staff endpoints require an authenticated admin/agent (see ``app.api.support``).
* Every ticket carries a unique ``SUP-YYYY-XXXXXX`` tracking code generated
  on the backend; uniqueness is enforced by a DB unique constraint, with a
  small retry loop for the (astronomically unlikely) collision.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.logging import get_logger
from app.core.security import ConflictError, NotFoundError, ValidationError, new_ticket_tracking_code
from app.database.base import utcnow
from app.models import Business, Customer, SupportMessage, SupportTicket, TicketStatus, User
from app.models.support import MessageAuthor, TicketPriority
from app.schemas.support import TicketCreate

logger = get_logger(__name__)

_MAX_TRACKING_ATTEMPTS = 5


class SupportService:
    def __init__(self, db: Session, business: Business) -> None:
        self.db = db
        self.business = business

    # ------------------------------------------------------------- create --
    def create_ticket(self, payload: TicketCreate) -> SupportTicket:
        subject = payload.subject.strip()
        body = payload.body.strip()
        if not subject:
            raise ValidationError("subject must not be empty", code="empty_subject")
        if not body:
            raise ValidationError("body must not be empty", code="empty_body")

        customer = None
        if payload.customer_id:
            customer = (
                self.db.query(Customer)
                .filter(
                    Customer.id == payload.customer_id,
                    Customer.business_id == self.business.id,
                )
                .first()
            )
            if customer is None:
                raise NotFoundError("customer not found for this business", code="customer_not_found")

        ticket = None
        for _attempt in range(_MAX_TRACKING_ATTEMPTS):
            tracking = new_ticket_tracking_code()
            if self.db.query(SupportTicket.id).filter(SupportTicket.tracking_code == tracking).first():
                continue  # pre-check; the DB unique constraint stays the backstop
            ticket = SupportTicket(
                tracking_code=tracking,
                business_id=self.business.id,
                customer_id=customer.id if customer else None,
                conversation_id=payload.conversation_id,
                subject=subject[:200],
                body=body,
                status=TicketStatus.NEW,
                priority=payload.priority,
                category=payload.category,
                language=payload.language if payload.language in ("en", "fa") else "en",
                created_via=payload.created_via,
                meta={"source": payload.created_via},
            )
            self.db.add(ticket)
            self.db.flush()
            break
        if ticket is None:  # pragma: no cover — 5 collisions in a row is effectively impossible
            raise ConflictError("could not generate a unique tracking code", code="tracking_code_collision")

        ticket.messages.append(
            SupportMessage(
                author_type=MessageAuthor.CUSTOMER if customer else MessageAuthor.SYSTEM,
                author_id=customer.id if customer else None,
                author_name=customer.name if customer else None,
                body=body,
            )
        )
        self.db.commit()
        logger.info("support ticket created code=%s via=%s", ticket.tracking_code, payload.created_via)
        return ticket

    # ------------------------------------------------------------ threads --
    def add_message(
        self,
        ticket: SupportTicket,
        *,
        author_type: str,
        body: str,
        author_id: str | None = None,
        author_name: str | None = None,
        is_internal_note: bool = False,
    ) -> SupportMessage:
        body = (body or "").strip()
        if not body:
            raise ValidationError("message body must not be empty", code="empty_message")
        message = SupportMessage(
            ticket_id=ticket.id,
            author_type=author_type,
            author_id=author_id,
            author_name=author_name,
            body=body,
            is_internal_note=bool(is_internal_note),
        )
        ticket.messages.append(message)
        if author_type == MessageAuthor.AGENT and ticket.first_responded_at is None and not is_internal_note:
            ticket.first_responded_at = utcnow()
            if ticket.status == TicketStatus.NEW:
                ticket.status = TicketStatus.OPEN
        ticket.updated_at = utcnow()
        self.db.commit()
        return message

    def thread(self, ticket: SupportTicket, *, include_internal: bool) -> list[SupportMessage]:
        messages = sorted(ticket.messages, key=lambda m: m.created_at)
        if include_internal:
            return messages
        return [m for m in messages if not m.is_internal_note]

    # -------------------------------------------------------------- query --
    def get_by_tracking(self, tracking_code: str) -> SupportTicket | None:
        tracking = (tracking_code or "").strip().upper()
        if not tracking:
            return None
        return (
            self.db.query(SupportTicket)
            .options(joinedload(SupportTicket.customer))
            .filter(
                SupportTicket.tracking_code == tracking,
                SupportTicket.business_id == self.business.id,
            )
            .first()
        )

    def get_by_id(self, ticket_id: str) -> SupportTicket | None:
        return (
            self.db.query(SupportTicket)
            .options(joinedload(SupportTicket.customer))
            .filter(SupportTicket.id == ticket_id, SupportTicket.business_id == self.business.id)
            .first()
        )

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        search: str | None = None,
        assigned_agent_id: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        query = self.db.query(SupportTicket).options(joinedload(SupportTicket.customer))
        query = query.filter(SupportTicket.business_id == self.business.id)
        if status:
            query = query.filter(SupportTicket.status == status)
        if priority:
            query = query.filter(SupportTicket.priority == priority)
        if category:
            query = query.filter(SupportTicket.category == category)
        if assigned_agent_id:
            query = query.filter(SupportTicket.assigned_agent_id == assigned_agent_id)
        if search:
            needle = f"%{search.strip()}%"
            customer_ids = [
                row.id
                for row in self.db.query(Customer.id)
                .filter(Customer.business_id == self.business.id)
                .filter(or_(Customer.name.ilike(needle), Customer.phone.ilike(needle), Customer.email.ilike(needle)))
                .all()
            ]
            query = query.filter(
                or_(
                    SupportTicket.tracking_code.ilike(needle),
                    SupportTicket.subject.ilike(needle),
                    SupportTicket.body.ilike(needle),
                    SupportTicket.customer_id.in_(customer_ids or ["-"]),
                )
            )
        order = {
            TicketPriority.URGENT: 0,
            TicketPriority.HIGH: 1,
            TicketPriority.NORMAL: 2,
            TicketPriority.LOW: 3,
        }
        tickets = query.order_by(SupportTicket.created_at.desc()).all()
        tickets.sort(key=lambda t: (order.get(t.priority, 4), -t.created_at.timestamp()))
        total = len(tickets)
        page_size = max(1, min(page_size, 100))
        page = max(1, page)
        start = (page - 1) * page_size
        return {
            "items": tickets[start : start + page_size],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": (total + page_size - 1) // page_size if page_size else 0,
        }

    # ------------------------------------------------------------ mutate --
    def update_ticket(
        self,
        ticket: SupportTicket,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        assigned_agent_id: str | None = None,
        actor: str = "agent",
    ) -> SupportTicket:
        now = utcnow()
        if status is not None and status != ticket.status:
            if status == TicketStatus.RESOLVED:
                ticket.resolved_at = now
                ticket.closed_at = None
            elif status == TicketStatus.CLOSED:
                ticket.closed_at = now
                if ticket.resolved_at is None:
                    ticket.resolved_at = now
            elif ticket.status in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
                ticket.resolved_at = None
                ticket.closed_at = None
            ticket.status = status
        if priority is not None:
            ticket.priority = priority
        if category is not None:
            ticket.category = category
        if assigned_agent_id is not None:
            if assigned_agent_id:
                agent = self.db.query(User).filter(User.id == assigned_agent_id, User.is_active.is_(True)).first()
                if agent is None:
                    raise NotFoundError("agent not found", code="agent_not_found")
            ticket.assigned_agent_id = assigned_agent_id or None
        ticket.updated_at = now
        self.db.commit()
        logger.info("ticket %s updated by %s", ticket.tracking_code, actor)
        return ticket

    # ------------------------------------------------------------- stats --
    def stats(self) -> dict[str, int]:
        tickets = self.db.query(SupportTicket).filter(SupportTicket.business_id == self.business.id).all()
        by_status = dict.fromkeys(TicketStatus.ALL, 0)
        for ticket in tickets:
            by_status[ticket.status] = by_status.get(ticket.status, 0) + 1
        return {
            "total": len(tickets),
            "open": sum(by_status.get(s, 0) for s in TicketStatus.OPEN_STATUSES),
            "resolved": by_status.get(TicketStatus.RESOLVED, 0),
            "closed": by_status.get(TicketStatus.CLOSED, 0),
            "by_status": by_status,
        }

    # -------------------------------------------------------------- views --
    @staticmethod
    def customer_view(ticket: SupportTicket, *, include_messages: bool = True) -> dict[str, Any]:
        data = {
            "tracking_code": ticket.tracking_code,
            "subject": ticket.subject,
            "status": ticket.status,
            "priority": ticket.priority,
            "category": ticket.category,
            "language": ticket.language,
            "created_at": ticket.created_at.isoformat(),
            "updated_at": ticket.updated_at.isoformat(),
        }
        if include_messages:
            data["messages"] = [
                {
                    "author_type": m.author_type,
                    "author_name": m.author_name,
                    "body": m.body,
                    "created_at": m.created_at.isoformat(),
                }
                for m in ticket.messages
                if not m.is_internal_note
            ]
        return data

    @staticmethod
    def staff_view(ticket: SupportTicket) -> dict[str, Any]:
        customer = ticket.customer
        return {
            "id": ticket.id,
            "tracking_code": ticket.tracking_code,
            "subject": ticket.subject,
            "body": ticket.body,
            "status": ticket.status,
            "priority": ticket.priority,
            "category": ticket.category,
            "language": ticket.language,
            "customer_id": ticket.customer_id,
            "customer_name": customer.name if customer else None,
            "customer_phone": customer.phone if customer else None,
            "customer_email": customer.email if customer else None,
            "conversation_id": ticket.conversation_id,
            "assigned_agent_id": ticket.assigned_agent_id,
            "created_via": ticket.created_via,
            "created_at": ticket.created_at.isoformat(),
            "updated_at": ticket.updated_at.isoformat(),
            "first_responded_at": ticket.first_responded_at.isoformat() if ticket.first_responded_at else None,
            "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
            "closed_at": ticket.closed_at.isoformat() if ticket.closed_at else None,
            "messages": [
                {
                    "id": m.id,
                    "author_type": m.author_type,
                    "author_name": m.author_name,
                    "body": m.body,
                    "is_internal_note": m.is_internal_note,
                    "created_at": m.created_at.isoformat(),
                }
                for m in sorted(ticket.messages, key=lambda m: m.created_at)
            ],
        }


__all__ = ["SupportService", "TicketPriority"]
