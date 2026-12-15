"""Booking engine tests: create, duplicate, capacity, cancel, update, availability."""

LETTERS = ["Ann", "Bob", "Cal", "Dot", "Eli", "Fox", "Gus", "Hal"]

from datetime import timedelta

import pytest

from app.booking.service import BookingService
from app.core.security import (
    DuplicateBookingError,
    OutsideOpeningHoursError,
    PolicyViolationError,
    ReservationNotFoundError,
    SlotUnavailableError,
)
from app.schemas.reservations import CustomerInline, ReservationCreate, ReservationUpdate


def make_command(at, *, party=2, name="Booker Person", phone="+15550001111", **extra):
    return ReservationCreate(
        party_size=party,
        reserved_at=at,
        customer=CustomerInline(name=name, phone=phone),
        source="api",
        **extra,
    )


class TestBookingCreation:
    def test_create_returns_confirmed_reference(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            reservation = service.create(make_command(friday_slot))
            assert reservation.reference.startswith("VX-")
            assert reservation.status == "pending"
            assert reservation.customer.name == "Booker Person"
            assert reservation.reserved_at.tzinfo is not None

    def test_availability_reflects_load(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            service.create(make_command(friday_slot, party=4))
            response = service.availability(day=friday_slot.date().isoformat(), party_size=2)
            slot = next(s for s in response.slots if s.local_time == "19:00")
            assert slot.available and slot.remaining_capacity == 5

    def test_past_date_rejected(self, db_manager, settings):
        past = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) - timedelta(days=2)
        with db_manager.session_factory() as db, pytest.raises(PolicyViolationError):
            BookingService(db, settings).create(make_command(past))

    def test_sunday_closed_rejected(self, db_manager, settings):
        from datetime import datetime, timezone

        # Find next Sunday.
        now = datetime.now(timezone.utc)
        days_ahead = (6 - now.weekday()) % 7
        sunday = (now + timedelta(days=days_ahead or 7)).replace(hour=19, minute=0, second=0, microsecond=0)
        with db_manager.session_factory() as db, pytest.raises(OutsideOpeningHoursError):
            BookingService(db, settings).create(make_command(sunday))

    def test_missing_contact_rejected(self, db_manager, settings, friday_slot):
        import pytest

        with db_manager.session_factory() as db, pytest.raises(Exception):
            BookingService(db, settings).create(
                ReservationCreate(
                    party_size=2,
                    reserved_at=friday_slot,
                    customer=CustomerInline(name="No Contact"),  # no phone/email
                )
            )


class TestDuplicateProtection:
    def test_same_customer_blocked(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            first = service.create(make_command(friday_slot, phone="+15550002222"))
            with pytest.raises(DuplicateBookingError):
                service.create(make_command(friday_slot + timedelta(minutes=30), phone="+15550002222"))
            assert first.status in ("pending", "confirmed")

    def test_cancel_frees_the_duplicate_guard(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            first = service.create(make_command(friday_slot, phone="+15550003333"))
            service.cancel(first.id, reason="test")
            rebooked = service.create(make_command(friday_slot, phone="+15550003333"))
            assert rebooked.reference != first.reference


class TestCapacityAndConflicts:
    def test_slot_exhaustion(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            # capacity_per_slot defaults to 6
            for index in range(6):
                service.create(make_command(friday_slot, party=1, name=LETTERS[index], phone=f"+15551000{index:04d}"))
            with pytest.raises(SlotUnavailableError):
                service.create(make_command(friday_slot, party=1, name="Overflow", phone="+15559990000"))

    def test_cancellation_restores_capacity(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            rows = [
                service.create(make_command(friday_slot, party=1, name=LETTERS[index], phone=f"+15552000{index:04d}"))
                for index in range(6)
            ]
            service.cancel(rows[0].id, reason="freeing seat")
            extra = service.create(make_command(friday_slot, party=1, name="Late", phone="+15559991111"))
            assert extra.status == "pending"


class TestUpdateAndCancel:
    def test_update_party_and_time(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            reservation = service.create(make_command(friday_slot))
            updated = service.update(
                reservation.id,
                ReservationUpdate(party_size=5, reserved_at=friday_slot + timedelta(hours=1)),
                actor="admin",
            )
            assert updated.party_size == 5
            assert updated.reserved_at == friday_slot + timedelta(hours=1)
            assert len(updated.history) == 2

    def test_cancel_is_idempotent_and_audited(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            reservation = service.create(make_command(friday_slot))
            once = service.cancel(reservation.id, reason="plan change")
            twice = service.cancel(reservation.id, reason="plan change")
            assert once.status == twice.status == "cancelled"
            assert len(reservation.history) >= 2

    def test_status_transitions_guarded(self, db_manager, settings, friday_slot):
        from app.core.security import BookingError

        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            reservation = service.create(make_command(friday_slot))
            service.cancel(reservation.id)
            with pytest.raises(BookingError):
                service.update(reservation.id, ReservationUpdate(status="confirmed"))

    def test_get_by_reference(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            reservation = service.create(make_command(friday_slot))
            found = service.get_by_reference(reservation.reference.lower())
            assert found.id == reservation.id
            with pytest.raises(ReservationNotFoundError):
                service.get_by_reference("VX-XXXXXX")


class TestAvailabilityEngine:
    def test_slots_within_opening_hours(self, db_manager, settings):
        from datetime import datetime, timezone

        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            # Any upcoming Friday
            now = datetime.now(timezone.utc)
            days_ahead = (4 - now.weekday()) % 7
            day = (now + timedelta(days=days_ahead or 7)).date()
            response = service.availability(day=day.isoformat(), party_size=2)
            times = [slot.local_time for slot in response.slots]
            assert times[0] == "17:00"
            assert times[-1] == "22:00"  # last seating fits a 90-minute visit before 23:30
            assert all(slot.reason is None or slot.reason == "fully booked" for slot in response.slots)

    def test_next_available_finds_alternatives(self, db_manager, settings, friday_slot):
        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            for index in range(6):
                service.create(make_command(friday_slot, party=1, name=LETTERS[index], phone=f"+15553000{index:04d}"))
            slots = service.next_available_slots(start_utc=friday_slot, party_size=2, limit=3)
            assert slots and all(slot["available"] for slot in slots)
            assert slots[0]["time"] != friday_slot.isoformat()
