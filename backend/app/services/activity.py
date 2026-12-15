"""Activity feed service — audited, human-readable event log."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.base import utcnow
from app.models import ActivityLog


class ActivityService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def log(
        self,
        *,
        business_id: str | None,
        category: str,
        action: str,
        summary: str,
        actor_type: str = "system",
        actor_id: str | None = None,
        extra: dict | None = None,
    ) -> ActivityLog:
        entry = ActivityLog(
            business_id=business_id,
            actor_type=actor_type,
            actor_id=actor_id,
            category=category,
            action=action,
            summary=summary,
            extra=extra,
        )
        self.db.add(entry)
        return entry

    def recent(self, *, business_id: str | None = None, limit: int = 20) -> list[ActivityLog]:
        stmt = select(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(limit)
        if business_id:
            stmt = stmt.where(ActivityLog.business_id == business_id)
        return list(self.db.execute(stmt).scalars().all())

    def touch_customer(self, customer_id: str) -> None:
        """Update last_interaction_at (helper used by CRM flows)."""
        from app.models import Customer

        customer = self.db.get(Customer, customer_id)
        if customer is not None:
            customer.last_interaction_at = utcnow()
