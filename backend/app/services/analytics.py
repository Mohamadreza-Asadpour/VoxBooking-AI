"""AnalyticsService — dashboard summary and conversation analytics.

Every number is computed from real database rows (or demo fixtures on the
frontend, which are clearly labelled). Nothing here is hard-coded.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.base import utcnow
from app.models import (
    ActivityLog,
    Business,
    BusinessSettings,
    Conversation,
    ConversationMessage,
    ConversationOutcome,
    ConversationStatus,
    Customer,
    Reservation,
    ReservationStatus,
)


class AnalyticsService:
    def __init__(self, db: Session, business: Business, settings_row: BusinessSettings) -> None:
        self.db = db
        self.business = business
        self.settings_row = settings_row
        self.tz = ZoneInfo(business.timezone)

    # ---------------------------------------------------------------- helpers
    def _local_day_bounds_utc(self, day: date) -> tuple[datetime, datetime]:
        start = datetime.combine(day, time.min, tzinfo=self.tz).astimezone(timezone.utc)
        end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=self.tz).astimezone(timezone.utc)
        return start, end

    def _reservation_count(self, *criteria) -> int:
        stmt = select(func.count(Reservation.id)).where(Reservation.business_id == self.business.id).where(*criteria)
        return int(self.db.execute(stmt).scalar() or 0)

    # -------------------------------------------------------------- dashboard
    def dashboard_summary(self, *, trend_days: int = 14) -> dict:
        now = utcnow()
        today_start, today_end = self._local_day_bounds_utc(now.astimezone(self.tz).date())

        total = self._reservation_count()
        active = self._reservation_count(Reservation.status.in_(ReservationStatus.ACTIVE))
        cancelled = self._reservation_count(Reservation.status == ReservationStatus.CANCELLED)
        completed = self._reservation_count(Reservation.status == ReservationStatus.COMPLETED)
        pending = self._reservation_count(Reservation.status == ReservationStatus.PENDING)
        today = self._reservation_count(
            Reservation.reserved_at >= today_start,
            Reservation.reserved_at < today_end,
        )
        upcoming = self._reservation_count(
            Reservation.reserved_at >= now,
            Reservation.status.in_(ReservationStatus.ACTIVE),
        )

        trends: list[dict] = []
        for offset in range(trend_days - 1, -1, -1):
            day = (now.astimezone(self.tz) - timedelta(days=offset)).date()
            day_start, day_end = self._local_day_bounds_utc(day)
            stmt = (
                select(Reservation.status, func.count(Reservation.id))
                .where(Reservation.business_id == self.business.id)
                .where(Reservation.reserved_at >= day_start)
                .where(Reservation.reserved_at < day_end)
                .group_by(Reservation.status)
            )
            by_status = dict(self.db.execute(stmt).all())
            trends.append(
                {
                    "date": day.isoformat(),
                    "total": sum(by_status.values()),
                    "created": sum(count for status, count in by_status.items() if status in ReservationStatus.ACTIVE),
                    "cancelled": by_status.get(ReservationStatus.CANCELLED, 0),
                    "by_status": by_status,
                }
            )

        status_stmt = (
            select(Reservation.status, func.count(Reservation.id))
            .where(Reservation.business_id == self.business.id)
            .group_by(Reservation.status)
        )
        status_distribution = dict(self.db.execute(status_stmt).all())

        recent_activity = [
            {
                "id": entry.id,
                "category": entry.category,
                "action": entry.action,
                "summary": entry.summary,
                "actor_type": entry.actor_type,
                "created_at": entry.created_at,
            }
            for entry in self.db.execute(
                select(ActivityLog)
                .where(ActivityLog.business_id == self.business.id)
                .order_by(ActivityLog.created_at.desc())
                .limit(12)
            )
            .scalars()
            .all()
        ]

        upcoming_rows = (
            self.db.execute(
                select(Reservation)
                .where(Reservation.business_id == self.business.id)
                .where(Reservation.reserved_at >= now)
                .where(Reservation.status.in_(ReservationStatus.ACTIVE))
                .order_by(Reservation.reserved_at)
                .limit(8)
            )
            .scalars()
            .all()
        )

        recent_conversations = (
            self.db.execute(
                select(Conversation)
                .where(Conversation.business_id == self.business.id)
                .order_by(Conversation.started_at.desc())
                .limit(8)
            )
            .scalars()
            .all()
        )

        customer_total = int(
            self.db.execute(select(func.count(Customer.id)).where(Customer.business_id == self.business.id)).scalar()
            or 0
        )

        cancellation_rate = round((cancelled / total) * 100, 1) if total else 0.0

        return {
            "totals": {
                "reservations": total,
                "today": today,
                "pending": pending,
                "completed": completed,
                "cancelled": cancelled,
                "active": active,
                "upcoming": upcoming,
                "customers": customer_total,
            },
            "cancellation_rate": cancellation_rate,
            "trends": trends,
            "status_distribution": status_distribution,
            "recent_activity": recent_activity,
            "upcoming_reservations": upcoming_rows,
            "recent_conversations": recent_conversations,
        }

    # ------------------------------------------------------------ conversations
    def conversation_overview(self, *, volume_days: int = 14) -> dict:
        now = utcnow()
        total = int(
            self.db.execute(
                select(func.count(Conversation.id)).where(Conversation.business_id == self.business.id)
            ).scalar()
            or 0
        )
        completed_rows = (
            self.db.execute(
                select(Conversation)
                .where(Conversation.business_id == self.business.id)
                .where(Conversation.status == ConversationStatus.COMPLETED)
            )
            .scalars()
            .all()
        )

        durations = [c.duration_seconds or 0 for c in completed_rows if c.duration_seconds]
        avg_duration = round(sum(durations) / len(durations), 1) if durations else 0.0

        booked = sum(1 for c in completed_rows if c.outcome == ConversationOutcome.BOOKING_CREATED)
        modified = sum(1 for c in completed_rows if c.outcome == ConversationOutcome.BOOKING_MODIFIED)
        cancelled_out = sum(1 for c in completed_rows if c.outcome == ConversationOutcome.BOOKING_CANCELLED)
        unsuccessful = sum(1 for c in completed_rows if c.outcome in (ConversationOutcome.UNRESOLVED, None))
        conversion_rate = round((booked / len(completed_rows)) * 100, 1) if completed_rows else 0.0

        latency_rows = (
            self.db.execute(
                select(ConversationMessage.latency_ms)
                .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
                .where(Conversation.business_id == self.business.id)
                .where(ConversationMessage.role == "assistant")
                .where(ConversationMessage.latency_ms.isnot(None))
            )
            .scalars()
            .all()
        )
        avg_latency = round(sum(latency_rows) / len(latency_rows)) if latency_rows else 0

        volume: list[dict] = []
        for offset in range(volume_days - 1, -1, -1):
            day = (now.astimezone(self.tz) - timedelta(days=offset)).date()
            start, end = self._local_day_bounds_utc(day)
            count = int(
                self.db.execute(
                    select(func.count(Conversation.id))
                    .where(Conversation.business_id == self.business.id)
                    .where(Conversation.started_at >= start)
                    .where(Conversation.started_at < end)
                ).scalar()
                or 0
            )
            volume.append({"date": day.isoformat(), "conversations": count})

        lang_stmt = (
            select(Conversation.language, func.count(Conversation.id))
            .where(Conversation.business_id == self.business.id)
            .group_by(Conversation.language)
        )
        language_distribution = dict(self.db.execute(lang_stmt).all())

        return {
            "totals": {
                "conversations": total,
                "completed": len(completed_rows),
                "booked": booked,
                "modified": modified,
                "cancelled": cancelled_out,
                "unsuccessful": unsuccessful,
            },
            "average_duration_seconds": avg_duration,
            "booking_conversion_rate": conversion_rate,
            "average_response_time_ms": avg_latency,
            "volume": volume,
            "language_distribution": language_distribution,
        }

    def top_requests(self, *, limit: int = 6) -> list[dict]:
        """Bucket the first user message of each conversation into intent groups."""
        stmt = (
            select(ConversationMessage.content, Conversation.language)
            .join(Conversation, ConversationMessage.conversation_id == Conversation.id)
            .where(Conversation.business_id == self.business.id)
            .where(ConversationMessage.role == "user")
            .order_by(Conversation.started_at.desc())
            .limit(300)
        )
        buckets: dict[str, int] = {}
        samples: dict[str, str] = {}
        for content, language in self.db.execute(stmt):
            if not content:
                continue
            label = _classify_request(content, language or "en")
            buckets[label] = buckets.get(label, 0) + 1
            samples.setdefault(label, content[:120])
        ranked = sorted(buckets.items(), key=lambda item: -item[1])[:limit]
        return [{"request": label, "count": count, "sample": samples.get(label)} for label, count in ranked]


_INTENT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("booking", ("book", "reserve", "table", "reservation", "رزرو", "میز", "نوبت")),
    ("modification", ("change", "move", "reschedule", "تغییر", "جابجا", "عقب")),
    ("cancellation", ("cancel", "لغو", "کنسل")),
    ("availability", ("available", "availability", "slot", "free", "ظرفیت", "خالی", "آزاد")),
    ("hours", ("open", "hours", "close", "ساعت", "باز", "بسته")),
    ("policy", ("policy", "cancellation policy", "deposit", "قوانین", "قانون")),
    ("menu", ("menu", "vegetarian", "منو", "غذا")),
)


def _classify_request(text: str, language: str) -> str:
    lowered = text.lower()
    for label, keywords in _INTENT_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return label
    return "other"


__all__ = ["AnalyticsService"]
