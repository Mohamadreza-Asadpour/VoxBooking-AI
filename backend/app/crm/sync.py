"""CRMSyncService — retryable, failure-isolated CRM synchronisation.

Design guarantees:
* Booking transactions NEVER depend on CRM success. Events are recorded after
  commit and retried with exponential backoff.
* A permanently failing integration degrades to ``status=error`` on the
  Integration row + activity log; no booking data is lost or corrupted.
* Credentials are read from settings only (never stored in the database).
"""

from __future__ import annotations

import time
from dataclasses import asdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.crm.base import CRMResult, SyncOperation
from app.crm.hubspot import HubSpotCRMProvider
from app.crm.internal import InternalCRMProvider
from app.models import Customer, Integration

logger = get_logger(__name__)

MAX_QUEUE = 500


class CRMSyncService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    # ------------------------------------------------------------- providers
    def get_crm_provider(self) -> HubSpotCRMProvider | InternalCRMProvider:
        if self.settings.hubspot_api_token:
            return HubSpotCRMProvider(self.settings.hubspot_api_token)
        return InternalCRMProvider(self.db)

    def record_integration_status(
        self,
        *,
        provider: str,
        result: CRMResult | None = None,
        configured: bool | None = None,
    ) -> Integration:
        row = (
            self.db.execute(select(Integration).where(Integration.provider == provider, Integration.type == "crm"))
            .scalars()
            .first()
        )
        if row is None:
            row = Integration(name=provider, type="crm", provider=provider)
            self.db.add(row)
        if configured is not None:
            row.configured = configured
            row.status = "not_configured" if not configured else row.status or "healthy"
        if result is not None:
            row.last_synced_at = None if result.skipped else datetime.now(timezone.utc)
            row.last_error = result.error
            if result.skipped:
                row.status = "not_configured"
            elif result.ok:
                row.status = "healthy"
            else:
                row.status = "error"
        self.db.flush()
        return row

    # ---------------------------------------------------------------- events
    def record_booking_event(
        self, *, customer_id: str, event: str, summary: str, detail: dict | None = None
    ) -> CRMResult:
        """Fire-and-forget sync hook called after booking commits."""
        provider = self.get_crm_provider()
        if isinstance(provider, InternalCRMProvider):
            # Internal CRM keeps data in-app: nothing to mirror.
            result = provider.log_activity(customer_id=customer_id, kind=event, summary=summary)
            self.db.commit()
            return result

        operation = SyncOperation(
            kind="activity",
            customer_id=customer_id,
            payload={"event": event, "summary": summary, "detail": detail or {}},
        )
        result = self._attempt_with_retry(provider, operation)
        self.record_integration_status(provider=provider.name, result=result)
        self.db.commit()
        return result

    def sync_customer(self, customer: Customer) -> CRMResult:
        """Upsert one customer to the external CRM (internal provider = no-op)."""
        provider = self.get_crm_provider()
        if isinstance(provider, InternalCRMProvider):
            result = provider.upsert_contact(
                customer_id=customer.id,
                name=customer.name,
                email=customer.email,
                phone=customer.phone,
            )
            self.record_integration_status(provider=provider.name, result=None, configured=True)
            self.db.commit()
            return result

        operation = SyncOperation(
            kind="contact_upsert",
            customer_id=customer.id,
            payload={
                "name": customer.name,
                "email": customer.email,
                "phone": customer.phone,
                "properties": {"preferred_language": customer.preferred_language},
            },
        )
        result = self._attempt_with_retry(provider, operation)
        if result.ok:
            customer.crm_external_id = result.external_id
        self.record_integration_status(provider=provider.name, result=result)
        self.db.commit()
        return result

    def flush_pending(self, *, limit: int = 20) -> int:
        """Retry queued external-CRM operations (called by a worker/cron)."""
        provider = self.get_crm_provider()
        if isinstance(provider, InternalCRMProvider):
            return 0
        synced = 0
        for customer in self.db.execute(
            select(Customer)
            .where(Customer.business_id.isnot(None))
            .where(Customer.crm_synced_at.is_(None))
            .limit(limit)
        ).scalars():
            result = provider.upsert_contact(
                customer_id=customer.id,
                name=customer.name,
                email=customer.email,
                phone=customer.phone,
            )
            if result.ok:
                customer.crm_external_id = result.external_id
                customer.crm_synced_at = datetime.now(timezone.utc)
                synced += 1
        self.db.commit()
        return synced

    # -------------------------------------------------------------- internal
    def _attempt_with_retry(self, provider, operation: SyncOperation) -> CRMResult:
        """Exponential backoff retry; returns the last result honestly."""
        result = CRMResult(ok=False, provider=provider.name, error="not attempted")
        for attempt in range(1, self.settings.crm_sync_max_attempts + 1):
            try:
                if operation.kind == "contact_upsert":
                    result = provider.upsert_contact(
                        customer_id=operation.customer_id,
                        name=operation.payload.get("name", ""),
                        email=operation.payload.get("email"),
                        phone=operation.payload.get("phone"),
                        properties=operation.payload.get("properties"),
                    )
                elif operation.kind == "note":
                    result = provider.add_note(
                        customer_id=operation.customer_id,
                        body=operation.payload.get("body", ""),
                    )
                else:
                    result = provider.log_activity(
                        customer_id=operation.customer_id,
                        kind=operation.payload.get("event", "event"),
                        summary=operation.payload.get("summary", ""),
                    )
                if result.ok or result.skipped:
                    return result
            except Exception as exc:
                result = CRMResult(ok=False, provider=provider.name, error=str(exc))
            if attempt < self.settings.crm_sync_max_attempts:
                delay = self.settings.crm_sync_backoff_seconds * (2 ** (attempt - 1))
                logger.info("crm retry %s/%s in %.1fs", attempt, self.settings.crm_sync_max_attempts, delay)
                time.sleep(min(delay, 8.0))
        logger.error("crm sync failed after retries: %s", asdict(result))
        return result


def get_crm_provider(db_session: Session, settings: Settings | None = None):
    return CRMSyncService(db_session, settings).get_crm_provider()


__all__ = ["MAX_QUEUE", "CRMSyncService", "get_crm_provider"]
