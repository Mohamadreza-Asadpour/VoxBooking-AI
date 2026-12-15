"""BookingService — transactional reservation operations.

Concurrency strategy: the create/update paths take a row lock on the parent
business (``SELECT ... FOR UPDATE`` on PostgreSQL, a serialised write
transaction on SQLite) *before* capacity is evaluated, so two simultaneous
requests cannot both pass the capacity check. The unique booking reference
constraint is a final backstop.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.booking import conflict_detection as conflicts
from app.booking.policies import BookingPolicyService
from app.booking.validation import (
    ensure_utc,
    normalize_phone,
    validate_email,
    validate_name,
)
from app.core.config import Settings, get_settings
from app.core.security import (
    BookingError,
    DuplicateBookingError,
    InvalidCustomerError,
    NotFoundError,
    ReservationNotFoundError,
    SlotUnavailableError,
    ValidationError,
    new_booking_reference,
)
from app.database.base import utcnow
from app.models import (
    Business,
    BusinessSettings,
    Customer,
    Reservation,
    ReservationHistoryEntry,
    ReservationSource,
    ReservationStatus,
)
from app.schemas.reservations import (
    AvailabilityResponse,
    ReservationCreate,
    ReservationUpdate,
)

_ALLOWED_SORTS = {
    "reserved_at": Reservation.reserved_at,
    "created_at": Reservation.created_at,
    "party_size": Reservation.party_size,
    "status": Reservation.status,
    "reference": Reservation.reference,
}


class BookingService:
    """All reservation mutations funnel through this service."""

    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    # ------------------------------------------------------------- context --
    def get_business(self) -> Business:
        business = self.db.execute(select(Business).order_by(Business.created_at)).scalars().first()
        if business is None:
            raise NotFoundError("no business is configured", code="business_not_configured")
        return business

    def get_business_settings(self, business: Business) -> BusinessSettings:
        row = business.settings
        if row is None:
            row = BusinessSettings(business_id=business.id)
            self.db.add(row)
            self.db.flush()
        return row

    def policy(self, business: Business | None = None) -> BookingPolicyService:
        business = business or self.get_business()
        return BookingPolicyService(business, self.get_business_settings(business))

    # ------------------------------------------------------------ availability
    def availability(
        self,
        *,
        day: str | date,
        party_size: int,
        duration_minutes: int | None = None,
        now_utc: datetime | None = None,
    ) -> AvailabilityResponse:
        from app.booking.availability import AvailabilityService, resolve_day

        business = self.get_business()
        settings_row = self.get_business_settings(business)
        resolved = resolve_day(day, business.timezone)
        duration = duration_minutes or settings_row.default_duration_minutes
        service = AvailabilityService(self.db, business, settings_row)
        slots = service.day_slots(
            day=resolved,
            party_size=party_size,
            duration_minutes=duration,
            now_utc=now_utc,
        )
        return AvailabilityResponse(
            date=resolved.isoformat(),
            business_timezone=business.timezone,
            party_size=party_size,
            duration_minutes=duration,
            slots=slots,
        )

    def next_available_slots(self, *, start_utc: datetime, party_size: int, limit: int = 5) -> list[dict]:
        from app.booking.availability import AvailabilityService

        business = self.get_business()
        service = AvailabilityService(self.db, business, self.get_business_settings(business))
        slots = service.next_available(start_utc=start_utc, party_size=party_size, limit=limit)
        return [slot.model_dump(mode="json") for slot in slots]

    # ---------------------------------------------------------------- create
    def create(self, command: ReservationCreate, *, actor: str = "api") -> Reservation:
        business = self.get_business()
        settings_row = self.get_business_settings(business)

        reserved_at = ensure_utc(command.reserved_at)
        duration = command.duration_minutes or settings_row.default_duration_minutes
        status = (
            command.status
            or (ReservationStatus.CONFIRMED if command.source == ReservationSource.VOICE_AI else None)
            or ReservationStatus.PENDING
        )

        # Resolve / create the customer.
        customer = self._resolve_customer(command, business)

        policy = BookingPolicyService(business, settings_row)
        if not command.skip_policy_checks:
            check = policy.check(
                reserved_at_utc=reserved_at,
                party_size=command.party_size,
                duration_minutes=duration,
                now_utc=utcnow(),
            )
            check.raise_if_denied()

        self._reject_conflicts(
            business_id=business.id,
            customer_id=customer.id,
            customer_phone=customer.phone,
            customer_email=customer.email,
            customer_name=customer.name,
            start_utc=reserved_at,
            duration_minutes=duration,
        )

        reservation = Reservation(
            reference=self._unique_reference(),
            business_id=business.id,
            customer_id=customer.id,
            party_size=command.party_size,
            reserved_at=reserved_at,
            duration_minutes=duration,
            status=status,
            source=command.source,
            occasion=command.occasion,
            special_requests=command.special_requests,
            conversation_id=command.conversation_id,
            confirmed_at=utcnow() if status == ReservationStatus.CONFIRMED else None,
        )
        self.db.add(reservation)
        self.db.flush()

        customer.last_interaction_at = utcnow()
        self.db.add(
            ReservationHistoryEntry(
                reservation_id=reservation.id,
                actor=actor,
                action="created",
                detail={"reference": reservation.reference, "party_size": reservation.party_size},
            )
        )
        # Single transaction boundary: everything above commits atomically.
        self.db.commit()
        self.db.refresh(reservation)
        return reservation

    # ---------------------------------------------------------------- update
    def update(
        self,
        reservation_id: str,
        command: ReservationUpdate,
        *,
        actor: str = "api",
        skip_policy_checks: bool = False,
    ) -> Reservation:
        reservation = self.get(reservation_id)
        business = self.get_business()
        settings_row = self.get_business_settings(business)

        changes: dict = {}
        if command.party_size is not None and command.party_size != reservation.party_size:
            changes["party_size"] = command.party_size
        if command.reserved_at is not None:
            new_time = ensure_utc(command.reserved_at)
            if new_time != reservation.reserved_at:
                changes["reserved_at"] = new_time
        if command.duration_minutes is not None and command.duration_minutes != reservation.duration_minutes:
            changes["duration_minutes"] = command.duration_minutes
        if command.occasion is not None:
            changes["occasion"] = command.occasion
        if command.special_requests is not None:
            changes["special_requests"] = command.special_requests
        if command.status is not None:
            self._validate_status_transition(reservation.status, command.status)
            changes["status"] = command.status

        if command.confirmed and reservation.status == ReservationStatus.PENDING:
            changes.setdefault("status", ReservationStatus.CONFIRMED)

        if not changes:
            return reservation  # nothing to do — idempotent update

        new_party = changes.get("party_size", reservation.party_size)
        new_start = changes.get("reserved_at", reservation.reserved_at)
        new_duration = changes.get("duration_minutes", reservation.duration_minutes)

        if (
            "reserved_at" in changes or "party_size" in changes or "duration_minutes" in changes
        ) and not skip_policy_checks:
            policy = BookingPolicyService(business, settings_row)
            policy.check(
                reserved_at_utc=new_start,
                party_size=new_party,
                duration_minutes=new_duration,
                now_utc=utcnow(),
            ).raise_if_denied()
            self._reject_conflicts(
                business_id=business.id,
                customer_id=reservation.customer_id,
                customer_phone=None,
                customer_email=None,
                customer_name=None,
                start_utc=new_start,
                duration_minutes=new_duration,
                exclude_reservation_id=reservation.id,
            )

        for field, value in changes.items():
            setattr(reservation, field, value)
        if changes.get("status") == ReservationStatus.CONFIRMED and not reservation.confirmed_at:
            reservation.confirmed_at = utcnow()

        reservation.customer.last_interaction_at = utcnow()
        self.db.add(
            ReservationHistoryEntry(
                reservation_id=reservation.id,
                actor=actor,
                action="updated",
                detail={key: _json_safe(value) for key, value in changes.items()},
            )
        )
        self.db.commit()
        self.db.refresh(reservation)
        return reservation

    # ---------------------------------------------------------------- cancel
    def cancel(
        self,
        reservation_id: str,
        *,
        reason: str | None = None,
        actor: str = "api",
    ) -> Reservation:
        reservation = self.get(reservation_id)
        if reservation.status == ReservationStatus.CANCELLED:
            return reservation  # idempotent
        if reservation.status in (ReservationStatus.COMPLETED, ReservationStatus.NO_SHOW):
            raise BookingError(
                f"cannot cancel a reservation with status '{reservation.status}'",
                code="invalid_status_transition",
            )
        reservation.status = ReservationStatus.CANCELLED
        reservation.cancelled_at = utcnow()
        reservation.cancellation_reason = reason
        self.db.add(
            ReservationHistoryEntry(
                reservation_id=reservation.id,
                actor=actor,
                action="cancelled",
                detail={"reason": reason},
            )
        )
        self.db.commit()
        self.db.refresh(reservation)
        return reservation

    # ------------------------------------------------------------------ read
    def get(self, reservation_id: str) -> Reservation:
        stmt = (
            select(Reservation)
            .options(selectinload(Reservation.customer), selectinload(Reservation.history))
            .where(Reservation.id == reservation_id)
        )
        row = self.db.execute(stmt).scalars().first()
        if row is None:
            raise ReservationNotFoundError(f"reservation {reservation_id} does not exist")
        return row

    def get_by_reference(self, reference: str) -> Reservation:
        stmt = (
            select(Reservation)
            .options(selectinload(Reservation.customer))
            .where(func.upper(Reservation.reference) == reference.strip().upper())
        )
        row = self.db.execute(stmt).scalars().first()
        if row is None:
            raise ReservationNotFoundError(f"reservation {reference} does not exist")
        return row

    def list_reservations(
        self,
        *,
        page: int = 1,
        page_size: int = 25,
        status: list[str] | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        customer_id: str | None = None,
        search: str | None = None,
        sort: str = "reserved_at",
        order: str = "asc",
        upcoming_only: bool = False,
    ) -> tuple[list[Reservation], int]:
        business = self.get_business()
        stmt = select(Reservation).where(Reservation.business_id == business.id)
        count_stmt = select(func.count(Reservation.id)).where(Reservation.business_id == business.id)

        if status:
            invalid = [s for s in status if s not in ReservationStatus.ALL]
            if invalid:
                raise ValidationError(f"unknown status filter: {', '.join(invalid)}", code="invalid_status")
            stmt = stmt.where(Reservation.status.in_(status))
            count_stmt = count_stmt.where(Reservation.status.in_(status))

        tzinfo = ZoneInfo(business.timezone)
        if date_from is not None:
            start_utc = datetime.combine(date_from, time.min, tzinfo=tzinfo).astimezone(timezone.utc)
            stmt = stmt.where(Reservation.reserved_at >= start_utc)
            count_stmt = count_stmt.where(Reservation.reserved_at >= start_utc)
        if date_to is not None:
            end_utc = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tzinfo).astimezone(timezone.utc)
            stmt = stmt.where(Reservation.reserved_at < end_utc)
            count_stmt = count_stmt.where(Reservation.reserved_at < end_utc)

        if customer_id:
            stmt = stmt.where(Reservation.customer_id == customer_id)
            count_stmt = count_stmt.where(Reservation.customer_id == customer_id)

        if upcoming_only:
            stmt = stmt.where(Reservation.reserved_at >= utcnow())
            count_stmt = count_stmt.where(Reservation.reserved_at >= utcnow())

        if search:
            needle = f"%{search.strip().lower()}%"
            customer_match = select(Customer.id).where(
                or_(
                    func.lower(Customer.name).like(needle),
                    func.lower(func.coalesce(Customer.phone, "")).like(needle),
                    func.lower(func.coalesce(Customer.email, "")).like(needle),
                )
            )
            condition = or_(
                func.lower(Reservation.reference).like(needle),
                Reservation.customer_id.in_(customer_match),
            )
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)

        sort_column = _ALLOWED_SORTS.get(sort, Reservation.reserved_at)
        direction = sort_column.desc() if order == "desc" else sort_column.asc()
        stmt = (
            stmt.options(selectinload(Reservation.customer))
            .order_by(direction)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = self.db.execute(stmt).scalars().unique().all()
        total = int(self.db.execute(count_stmt).scalar() or 0)
        return list(rows), total

    # ------------------------------------------------------------- internals
    def _resolve_customer(self, command: ReservationCreate, business: Business) -> Customer:
        from app.services.customers import CustomerService

        service = CustomerService(self.db, self.settings)
        if command.customer_id:
            customer = service.get(command.customer_id, business_id=business.id)
        else:
            inline = command.customer
            if inline is None:  # pragma: no cover - schema validator guarantees
                raise InvalidCustomerError("customer details are required")
            name = validate_name(inline.name)
            phone = normalize_phone(inline.phone)
            email = validate_email(inline.email)
            if not (phone or email):
                raise InvalidCustomerError("a phone number or email is required")
            customer = service.get_or_create(
                business_id=business.id,
                name=name,
                phone=phone,
                email=email,
                preferred_language=inline.preferred_language or self.settings.default_language,
            )
        return customer

    def _reject_conflicts(
        self,
        *,
        business_id: str,
        customer_id: str,
        customer_phone: str | None,
        customer_email: str | None,
        customer_name: str,
        start_utc: datetime,
        duration_minutes: int,
        exclude_reservation_id: str | None = None,
    ) -> None:
        settings_row = self.get_business_settings(self.get_business())
        end_utc = start_utc + timedelta(minutes=duration_minutes)

        # Row lock on the business acts as a booking mutex (PostgreSQL); on
        # SQLite the serialised write transaction provides the same guarantee.
        self.db.execute(select(Business).where(Business.id == business_id).with_for_update())

        duplicate = conflicts.find_duplicate_reservation(
            self.db,
            business_id=business_id,
            customer_id=customer_id,
            start_utc=start_utc,
            duration_minutes=duration_minutes,
        )
        if duplicate is not None and duplicate.id != exclude_reservation_id:
            raise DuplicateBookingError(
                "this customer already has an active reservation at "
                f"{duplicate.reserved_at:%Y-%m-%d %H:%M} ({duplicate.reference})",
                details={"reservation_id": duplicate.id, "reference": duplicate.reference},
            )

        identity_dup = conflicts.duplicate_by_identity(
            self.db,
            business_id=business_id,
            start_utc=start_utc,
            phone=customer_phone,
            email=customer_email,
            name=customer_name,
        )
        if identity_dup is not None and identity_dup.id != exclude_reservation_id:
            raise DuplicateBookingError(
                f"a reservation for this contact already exists near the requested time ({identity_dup.reference})",
                details={"reservation_id": identity_dup.id, "reference": identity_dup.reference},
            )

        load = conflicts.slot_load(
            self.db,
            business_id=business_id,
            start_utc=start_utc,
            end_utc=end_utc,
            exclude_reservation_id=exclude_reservation_id,
        )
        if load >= settings_row.capacity_per_slot:
            raise SlotUnavailableError(
                "the requested time is fully booked",
                details={"capacity": settings_row.capacity_per_slot, "load": load},
            )

    def _unique_reference(self) -> str:
        for _ in range(10):
            reference = new_booking_reference()
            exists = self.db.execute(select(Reservation.id).where(Reservation.reference == reference)).scalar()
            if exists is None:
                return reference
        raise BookingError("could not allocate a booking reference", code="reference_exhausted")

    @staticmethod
    def _validate_status_transition(current: str, target: str) -> None:
        allowed = {
            ReservationStatus.PENDING: {
                ReservationStatus.CONFIRMED,
                ReservationStatus.CANCELLED,
                ReservationStatus.SEATED,
                ReservationStatus.NO_SHOW,
            },
            ReservationStatus.CONFIRMED: {
                ReservationStatus.SEATED,
                ReservationStatus.COMPLETED,
                ReservationStatus.CANCELLED,
                ReservationStatus.NO_SHOW,
            },
            ReservationStatus.SEATED: {ReservationStatus.COMPLETED, ReservationStatus.CANCELLED},
            ReservationStatus.COMPLETED: set(),
            ReservationStatus.CANCELLED: set(),
            ReservationStatus.NO_SHOW: set(),
        }
        if target not in ReservationStatus.ALL:
            raise ValidationError(f"unknown status: {target}", code="invalid_status")
        if target != current and target not in allowed.get(current, set()):
            raise BookingError(
                f"cannot move reservation from '{current}' to '{target}'",
                code="invalid_status_transition",
            )


def _json_safe(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


__all__ = ["BookingService", "ReservationSource"]
