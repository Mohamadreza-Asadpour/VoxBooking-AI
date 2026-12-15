"""Internal CRM provider — persists CRM data in the application database.

This is the default provider: every customer, note and interaction lives in
VoxBooking's own tables, so the product is fully functional without any
external CRM. External providers (e.g. HubSpot) *mirror* this data.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.crm.base import CRMResult
from app.database.base import utcnow
from app.models import Customer, CustomerNote


class InternalCRMProvider:
    name = "internal"
    configured = True

    def __init__(self, db: Session) -> None:
        self.db = db

    def health(self) -> CRMResult:
        return CRMResult(ok=True, provider=self.name, skipped=True, detail={"mode": "internal"})

    def upsert_contact(
        self,
        *,
        customer_id: str,
        name: str,
        email: str | None,
        phone: str | None,
        properties: dict | None = None,
    ) -> CRMResult:
        customer = self.db.get(Customer, customer_id)
        if customer is None:
            return CRMResult(ok=False, provider=self.name, error="customer not found")
        customer.name = name or customer.name
        customer.email = email or customer.email
        customer.phone = phone or customer.phone
        customer.crm_synced_at = utcnow()
        self.db.flush()
        return CRMResult(ok=True, provider=self.name, external_id=customer.id)

    def add_note(self, *, customer_id: str, body: str) -> CRMResult:
        customer = self.db.get(Customer, customer_id)
        if customer is None:
            return CRMResult(ok=False, provider=self.name, error="customer not found")
        note = CustomerNote(customer_id=customer_id, author="ai_agent", body=body[:2000])
        self.db.add(note)
        customer.last_interaction_at = utcnow()
        self.db.flush()
        return CRMResult(ok=True, provider=self.name, external_id=note.id)

    def log_activity(self, *, customer_id: str, kind: str, summary: str) -> CRMResult:
        """Internal provider stores interactions on the customer record."""
        customer = self.db.get(Customer, customer_id)
        if customer is None:
            return CRMResult(ok=False, provider=self.name, error="customer not found")
        customer.last_interaction_at = utcnow()
        self.db.flush()
        return CRMResult(
            ok=True, provider=self.name, external_id=customer_id, detail={"kind": kind, "summary": summary}
        )


__all__ = ["InternalCRMProvider"]
