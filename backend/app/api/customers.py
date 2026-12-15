"""Customer CRM endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.config import get_settings
from app.crm.sync import CRMSyncService
from app.schemas.common import Page
from app.schemas.customers import (
    CustomerCreate,
    CustomerDetail,
    CustomerNoteCreate,
    CustomerNoteRead,
    CustomerRead,
    CustomerUpdate,
)
from app.services.customers import CustomerService

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=Page[CustomerRead])
def list_customers(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    q: str | None = Query(None, max_length=80),
    vip: bool = Query(False),
    sort: str = Query("created_at", pattern="^(name|created_at|updated_at)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    service = CustomerService(db, settings)
    from app.booking.service import BookingService

    business = BookingService(db, settings).get_business()
    rows, total = service.list_customers(
        business_id=business.id,
        page=page,
        page_size=page_size,
        search=q,
        vip_only=vip,
        sort=sort,
        order=order,
    )
    return Page.build(
        items=[CustomerRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(
    command: CustomerCreate,
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    settings = get_settings()
    service = CustomerService(db, settings)
    from app.booking.service import BookingService

    business = BookingService(db, settings).get_business()
    customer = service.create(
        business_id=business.id,
        name=command.name,
        phone=command.phone,
        email=command.email,
        preferred_language=command.preferred_language,
        notes=command.notes,
        tags=command.tags,
        vip=command.vip,
    )
    try:
        CRMSyncService(db, settings).sync_customer(customer)
    except Exception:
        db.rollback()
    db.commit()
    return CustomerRead.model_validate(customer)


@router.get("/{customer_id}", response_model=CustomerDetail)
def get_customer(
    customer_id: str,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    bundle = CustomerService(db, settings).detail_bundle(customer_id)
    from app.schemas.customers import ConversationBrief
    from app.schemas.reservations import ReservationRead

    detail = CustomerDetail(
        **CustomerRead.model_validate(bundle["customer"]).model_dump(),
        stats=bundle["stats"],
        reservations=[ReservationRead.model_validate(row) for row in bundle["reservations"]],
        notes_history=[CustomerNoteRead.model_validate(row) for row in bundle["notes"]],
        conversations=[ConversationBrief.model_validate(row) for row in bundle["conversations"]],
    )
    return detail


@router.patch("/{customer_id}", response_model=CustomerRead)
def update_customer(
    customer_id: str,
    command: CustomerUpdate,
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    settings = get_settings()
    service = CustomerService(db, settings)
    customer = service.update(customer_id, command.model_dump(exclude_unset=True))
    return CustomerRead.model_validate(customer)


@router.post("/{customer_id}/notes", response_model=CustomerNoteRead, status_code=status.HTTP_201_CREATED)
def add_customer_note(
    customer_id: str,
    command: CustomerNoteCreate,
    db: Session = Depends(get_db),
    _admin: dict = Depends(require_admin),
):
    service = CustomerService(db, get_settings())
    note = service.add_note(customer_id, body=command.body, author=command.author)
    db.commit()
    return CustomerNoteRead.model_validate(note)


@router.get("/{customer_id}/notes", response_model=list[CustomerNoteRead])
def list_customer_notes(
    customer_id: str,
    db: Session = Depends(get_db),
):
    service = CustomerService(db, get_settings())
    return [CustomerNoteRead.model_validate(note) for note in service.list_notes(customer_id)]
