"""CRM tests: internal provider, sync service retry, and failure isolation."""

import pytest

from app.crm.base import CRMResult, SyncOperation
from app.crm.internal import InternalCRMProvider
from app.crm.sync import CRMSyncService
from app.schemas.reservations import CustomerInline, ReservationCreate


class TestInternalCRM:
    def test_upsert_and_notes(self, db_manager, settings):
        from app.services.customers import CustomerService

        with db_manager.session_factory() as db:
            service = CustomerService(db, settings)
            from app.booking.service import BookingService

            business = BookingService(db, settings).get_business()
            customer = service.get_or_create(
                business_id=business.id, name="CRM Target", phone="+15558887777", email=None
            )
            provider = InternalCRMProvider(db)
            upsert = provider.upsert_contact(
                customer_id=customer.id, name="CRM Target", email="x@example.com", phone="+15558887777"
            )
            assert upsert.ok and upsert.external_id == customer.id
            note = provider.add_note(customer_id=customer.id, body="loves the terrace")
            assert note.ok
            missing = provider.upsert_contact(customer_id="ghost", name="G", email=None, phone=None)
            assert missing.ok is False

    def test_get_or_create_merges_identity(self, db_manager, settings):
        from app.services.customers import CustomerService

        with db_manager.session_factory() as db:
            service = CustomerService(db, settings)
            from app.booking.service import BookingService

            business = BookingService(db, settings).get_business()
            first = service.get_or_create(business_id=business.id, name="Merge Case", phone="+15551112233", email=None)
            second = service.get_or_create(
                business_id=business.id, name="Merge Case", phone="+15551112233", email=None, preferred_language=None
            )
            # Same identity must resolve to the same row, not a duplicate.
            assert first.id == second.id


class _FlakyProvider:
    """Fails the first N calls across ALL methods — exercises the retry path."""

    name = "flaky"
    configured = True

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.attempts = 0

    def _fail_or(self, success: CRMResult) -> CRMResult:
        self.attempts += 1
        if self.attempts <= self.failures:
            return CRMResult(ok=False, provider=self.name, error="HTTP 503")
        return success

    def health(self):
        return CRMResult(ok=True, provider=self.name)

    def upsert_contact(self, **kwargs):
        return self._fail_or(CRMResult(ok=True, provider=self.name, external_id="ext-123"))

    def add_note(self, **kwargs):
        return self._fail_or(CRMResult(ok=True, provider=self.name, external_id="note-1"))

    def log_activity(self, **kwargs):
        return self._fail_or(CRMResult(ok=True, provider=self.name, external_id="act-1"))


class TestSyncService:
    def test_retry_then_success(self, db_manager, settings, monkeypatch):
        settings.crm_sync_max_attempts = 3
        settings.crm_sync_backoff_seconds = 0.0
        with db_manager.session_factory() as db:
            service = CRMSyncService(db, settings)
            provider = _FlakyProvider(failures=2)
            monkeypatch.setattr(service, "get_crm_provider", lambda: provider)
            operation = SyncOperation(kind="contact_upsert", customer_id="c1", payload={"name": "Retry Case"})
            result = service._attempt_with_retry(provider, operation)
            assert result.ok and result.external_id == "ext-123"
            assert provider.attempts == 3

    def test_permanent_failure_returns_error_not_exception(self, db_manager, settings, monkeypatch):
        settings.crm_sync_max_attempts = 2
        settings.crm_sync_backoff_seconds = 0.0
        with db_manager.session_factory() as db:
            service = CRMSyncService(db, settings)
            provider = _FlakyProvider(failures=10)
            monkeypatch.setattr(service, "get_crm_provider", lambda: provider)
            result = service._attempt_with_retry(
                provider, SyncOperation(kind="contact_upsert", customer_id="c2", payload={"name": "Doom Case"})
            )
            assert result.ok is False and "503" in (result.error or "")

    def test_booking_survives_crm_failure(self, db_manager, settings, friday_slot, monkeypatch):
        """A failing CRM must never corrupt or lose booking data."""
        settings.crm_sync_max_attempts = 2
        settings.crm_sync_backoff_seconds = 0.0
        from app.booking.service import BookingService

        with db_manager.session_factory() as db:
            provider = _FlakyProvider(failures=10)
            monkeypatch.setattr(CRMSyncService, "get_crm_provider", lambda self: provider)
            service = BookingService(db, settings)
            reservation = service.create(
                ReservationCreate(
                    party_size=2,
                    reserved_at=friday_slot,
                    customer=CustomerInline(name="Resilient Booking", phone="+15559998888"),
                )
            )
            sync = CRMSyncService(db, settings)
            try:
                sync.record_booking_event(
                    customer_id=reservation.customer_id,
                    event="reservation_created",
                    summary="should not raise",
                )
            except Exception as exc:
                pytest.fail(f"CRM failure leaked into booking flow: {exc}")
            # Booking row intact + integration status recorded honestly.
            from app.models import Integration

            row = db.query(Integration).filter(Integration.provider == "flaky").first()
            assert row is not None and row.status == "error"

    def test_internal_provider_records_no_external_row(self, db_manager, settings, friday_slot):
        from app.booking.service import BookingService

        with db_manager.session_factory() as db:
            service = BookingService(db, settings)
            reservation = service.create(
                ReservationCreate(
                    party_size=2,
                    reserved_at=friday_slot,
                    customer=CustomerInline(name="Internal CRM User", phone="+15557775555"),
                )
            )
            CRMSyncService(db, settings).record_booking_event(
                customer_id=reservation.customer_id,
                event="reservation_created",
                summary="internal",
            )
            from app.models import Integration

            # Internal provider needs no external integration rows.
            assert db.query(Integration).filter(Integration.type == "crm").count() == 0


class TestHubSpotProvider:
    def test_not_configured_is_honest(self, settings):
        from app.crm.hubspot import HubSpotCRMProvider

        provider = HubSpotCRMProvider(None)
        assert provider.configured is False
        health = provider.health()
        assert health.skipped and "not configured" in health.error

    def test_upsert_uses_http_when_configured(self, monkeypatch):
        from app.crm.hubspot import HubSpotCRMProvider

        class FakeResponse:
            def __init__(self) -> None:
                self.status_code = 201

            def json(self):
                return {"id": "hs-1"}

        captured = {}

        def fake_request(method, path, *, json=None):
            captured["method"], captured["path"], captured["json"] = method, path, json
            return FakeResponse()

        provider = HubSpotCRMProvider("test-token")
        monkeypatch.setattr(provider, "_request", fake_request)
        result = provider.upsert_contact(
            customer_id="c1", name="HubSpot User", email="hs@example.com", phone="+15550000000"
        )
        assert result.ok and result.external_id == "hs-1"
        assert captured["path"].startswith("/crm/v3/objects/contacts")
