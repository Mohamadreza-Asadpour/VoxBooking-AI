"""CustomerService — CRM customer lifecycle."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.booking.validation import normalize_phone, validate_email, validate_name
from app.core.config import Settings, get_settings
from app.core.security import CustomerNotFoundError, ValidationError
from app.database.base import utcnow
from app.models import (
    Conversation,
    Customer,
    CustomerNote,
    Reservation,
    ReservationStatus,
)


class CustomerService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    # ------------------------------------------------------------------ read
    def get(self, customer_id: str, *, business_id: str | None = None) -> Customer:
        row = self.db.get(Customer, customer_id)
        if row is None or (business_id and row.business_id != business_id):
            raise CustomerNotFoundError(f"customer {customer_id} does not exist")
        return row

    def list_customers(
        self,
        *,
        business_id: str,
        page: int = 1,
        page_size: int = 25,
        search: str | None = None,
        vip_only: bool = False,
        sort: str = "created_at",
        order: str = "desc",
    ) -> tuple[list[Customer], int]:
        stmt = select(Customer).where(Customer.business_id == business_id)
        count_stmt = select(func.count(Customer.id)).where(Customer.business_id == business_id)
        if search:
            needle = f"%{search.strip().lower()}%"
            condition = or_(
                func.lower(Customer.name).like(needle),
                func.lower(func.coalesce(Customer.phone, "")).like(needle),
                func.lower(func.coalesce(Customer.email, "")).like(needle),
            )
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        if vip_only:
            stmt = stmt.where(Customer.vip.is_(True))
            count_stmt = count_stmt.where(Customer.vip.is_(True))

        column = {
            "name": Customer.name,
            "created_at": Customer.created_at,
            "updated_at": Customer.updated_at,
        }.get(sort, Customer.created_at)
        stmt = stmt.order_by(column.desc() if order == "desc" else column.asc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self.db.execute(stmt).scalars().all()
        total = int(self.db.execute(count_stmt).scalar() or 0)
        return list(rows), total

    def find_by_contact(
        self, *, business_id: str, phone: str | None = None, email: str | None = None
    ) -> Customer | None:
        conditions = []
        if phone:
            conditions.append(Customer.phone == phone)
        if email:
            conditions.append(Customer.email == email)
        if not conditions:
            return None
        stmt = (
            select(Customer)
            .where(Customer.business_id == business_id)
            .where(or_(*conditions))
            .order_by(Customer.created_at)
        )
        return self.db.execute(stmt).scalars().first()

    # ----------------------------------------------------------------- write
    def get_or_create(
        self,
        *,
        business_id: str,
        name: str,
        phone: str | None,
        email: str | None,
        preferred_language: str | None = None,
    ) -> Customer:
        """Find by contact identity, otherwise create — the AI booking path."""
        phone = normalize_phone(phone)
        email = validate_email(email)
        if not (phone or email):
            raise ValidationError("phone or email required", code="invalid_customer")
        existing = self.find_by_contact(business_id=business_id, phone=phone, email=email)
        if existing is not None:
            changed = False
            if phone and existing.phone != phone:
                existing.phone = phone
                changed = True
            if email and existing.email != email:
                existing.email = email
                changed = True
            if name and existing.name != name:
                existing.name = name
                changed = True
            if preferred_language and existing.preferred_language != preferred_language:
                existing.preferred_language = preferred_language
                changed = True
            existing.last_interaction_at = utcnow()
            if changed:
                self.db.flush()
            return existing

        customer = Customer(
            business_id=business_id,
            name=name,
            phone=phone,
            email=email,
            preferred_language=preferred_language or self.settings.default_language,
            last_interaction_at=utcnow(),
        )
        self.db.add(customer)
        self.db.flush()
        return customer

    def create(
        self,
        *,
        business_id: str,
        name: str,
        phone: str | None,
        email: str | None,
        preferred_language: str = "en",
        notes: str | None = None,
        tags: list[str] | None = None,
        vip: bool = False,
    ) -> Customer:
        name = validate_name(name)
        phone = normalize_phone(phone)
        email = validate_email(email)
        if not (phone or email):
            raise ValidationError("a customer needs a phone or an email", code="invalid_customer")
        existing = self.find_by_contact(business_id=business_id, phone=phone, email=email)
        if existing is not None:
            from app.core.security import ConflictError

            raise ConflictError(
                "a customer with this contact information already exists",
                code="customer_exists",
                details={"customer_id": existing.id},
            )
        customer = Customer(
            business_id=business_id,
            name=name,
            phone=phone,
            email=email,
            preferred_language=preferred_language,
            notes=notes,
            tags=tags or [],
            vip=vip,
            last_interaction_at=utcnow(),
        )
        self.db.add(customer)
        self.db.flush()
        return customer

    def update(self, customer_id: str, fields: dict) -> Customer:
        customer = self.get(customer_id)
        if "name" in fields and fields["name"] is not None:
            customer.name = validate_name(fields["name"])
        if "phone" in fields and fields["phone"] is not None:
            customer.phone = normalize_phone(fields["phone"])
        if "email" in fields and fields["email"] is not None:
            customer.email = validate_email(fields["email"])
        for key in ("preferred_language", "notes", "tags", "vip"):
            if key in fields and fields[key] is not None:
                setattr(customer, key, fields[key])
        if not (customer.phone or customer.email):
            raise ValidationError("a customer needs a phone or an email", code="invalid_customer")
        self.db.commit()
        self.db.refresh(customer)
        return customer

    # ----------------------------------------------------------------- notes
    def add_note(self, customer_id: str, *, body: str, author: str = "admin") -> CustomerNote:
        customer = self.get(customer_id)
        if not body or not body.strip():
            raise ValidationError("note body must not be empty", code="invalid_note")
        note = CustomerNote(customer_id=customer.id, author=author, body=body.strip()[:2000])
        self.db.add(note)
        customer.last_interaction_at = utcnow()
        self.db.flush()
        return note

    def list_notes(self, customer_id: str) -> list[CustomerNote]:
        stmt = (
            select(CustomerNote).where(CustomerNote.customer_id == customer_id).order_by(CustomerNote.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    # ----------------------------------------------------------------- stats
    def detail_bundle(self, customer_id: str) -> dict:
        customer = self.get(customer_id)
        now = utcnow()
        reservations = (
            self.db.execute(
                select(Reservation)
                .options(selectinload(Reservation.history))
                .where(Reservation.customer_id == customer.id)
                .order_by(Reservation.reserved_at.desc())
                .limit(100)
            )
            .scalars()
            .all()
        )
        notes = self.list_notes(customer.id)
        conversations = (
            self.db.execute(
                select(Conversation)
                .where(Conversation.customer_id == customer.id)
                .order_by(Conversation.started_at.desc())
                .limit(50)
            )
            .scalars()
            .all()
        )
        upcoming = sum(1 for r in reservations if r.reserved_at >= now and r.status in ReservationStatus.ACTIVE)
        completed = [r.reserved_at for r in reservations if r.status == ReservationStatus.COMPLETED]
        stats = {
            "reservations_total": len(reservations),
            "reservations_upcoming": upcoming,
            "reservations_cancelled": sum(1 for r in reservations if r.status == ReservationStatus.CANCELLED),
            "conversations_total": len(conversations),
            "last_visit_at": max(completed) if completed else None,
        }
        return {
            "customer": customer,
            "reservations": reservations,
            "notes": notes,
            "conversations": conversations,
            "stats": stats,
        }

    def search_candidates(
        self, *, business_id: str, name: str | None, phone: str | None, email: str | None
    ) -> list[Customer]:
        """Fuzzy identity search used by the AI `search_customer` tool."""
        conditions = []
        if name and len(name) >= 3:
            conditions.append(func.lower(Customer.name).like(f"%{name.lower()}%"))
        if phone:
            digits = "".join(ch for ch in phone if ch.isdigit())
            if len(digits) >= 4:
                conditions.append(Customer.phone.like(f"%{digits}%"))
        if email:
            conditions.append(func.lower(Customer.email).like(f"%{email.lower()}%"))
        if not conditions:
            return []
        stmt = select(Customer).where(Customer.business_id == business_id).where(or_(*conditions)).limit(10)
        return list(self.db.execute(stmt).scalars().all())


__all__ = ["CustomerService"]
