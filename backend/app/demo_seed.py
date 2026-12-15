"""Demo data seeder — realistic sample data for a live backend demo.

Run:
    python -m app.demo_seed            # add demo data (idempotent-ish)
    python -m app.demo_seed --reset    # wipe reservations/conversations first

The generated rows are clearly tagged ``source='demo_seed'`` /
``channel='demo'`` so dashboards can distinguish seeded fixtures from real
traffic. Never run against production.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.database.session import get_manager
from app.models import (
    Conversation,
    ConversationMessage,
    ConversationOutcome,
    Customer,
    Reservation,
    ReservationSource,
    ReservationStatus,
)

logger = get_logger(__name__)

NAMES_EN = [
    "Sara Mousavi",
    "James Carter",
    "Lena Hoffman",
    "Omar Farouk",
    "Emily Chen",
    "Daniel Novak",
    "Priya Raman",
    "Marco Rossi",
    "Ava Thompson",
    "Hossein Karimi",
]
NAMES_FA = ["نیلوفر احمدی", "رضا محمدی", "سمیرا کاظمی", "امیر تهرانی", "مریم اسدی"]
GREETINGS = [
    "Hi, I'd like to book a table for {n} people {day} at {t}.",
    "Hello! Can we get a table for two this Friday evening?",
    "Good evening, do you have availability for 6 on Saturday?",
    "سلام، می‌خوام برای فردا ساعت ۸ شب یه میز برای {n} نفر رزرو کنم.",
    "سلام، برای جمعه میز چهارنفره دارید؟",
]
ASSISTANT_EN = [
    "Great news — that time is available. May I have your name?",
    "Your reservation is confirmed. Anything else I can help with?",
]
ASSISTANT_FA = [
    "خبر خوب — آن ساعت ظرفیت داریم. لطفاً نامتان را بفرمایید.",
    "رزرو شما تأیید شد. کار دیگری هست؟",
]

HOUR_SLOTS = [17, 18, 19, 20, 21]
random.seed(42)


def seed(*, reset: bool = False) -> None:
    settings = get_settings()
    manager = get_manager()
    manager.create_all()
    manager.seed_defaults(settings)
    db = manager.session_factory()
    try:
        business = db.query(__import__("app.models", fromlist=["Business"]).Business).first()
        if business is None:
            raise SystemExit("no business configured; run the app once first")
        if reset:
            db.query(ConversationMessage).delete()
            db.query(Conversation).delete()
            db.query(Reservation).delete()
            db.query(Customer).filter(Customer.business_id == business.id).delete()
            db.commit()
            logger.info("previous demo data removed")

        if db.query(Reservation).filter(Reservation.source == ReservationSource.DEMO_SEED).count() > 40:
            logger.info("demo seed already present — skipping (use --reset to regenerate)")
            return

        tz = ZoneInfo(business.timezone)
        now = datetime.now(tz)
        customers: list[Customer] = []

        for index, name in enumerate(NAMES_EN + NAMES_FA):
            customer = Customer(
                business_id=business.id,
                name=name,
                phone=f"+1555{random.randint(1000000, 9999999):07d}",
                email=f"{name.lower().replace(' ', '.').replace('‌', '')}@example.com",
                preferred_language="fa" if index >= len(NAMES_EN) else "en",
                tags=random.choice([[], [], ["regular"], ["vip"]]),
                vip=random.random() < 0.2,
                last_interaction_at=now - timedelta(days=random.randint(0, 20)),
            )
            db.add(customer)
            customers.append(customer)
        db.flush()

        reservations: list[Reservation] = []
        for offset in range(-21, 13):
            day = now + timedelta(days=offset)
            if day.weekday() == 6:  # Sunday closed
                continue
            for _ in range(random.randint(1, 3)):
                hour = random.choice(HOUR_SLOTS)
                local = day.replace(hour=hour, minute=random.choice([0, 30]), second=0, microsecond=0)
                if offset < 0:
                    status = random.choice(
                        [ReservationStatus.COMPLETED] * 6 + [ReservationStatus.CANCELLED, ReservationStatus.NO_SHOW]
                    )
                else:
                    status = random.choice(
                        [ReservationStatus.CONFIRMED] * 5 + [ReservationStatus.PENDING, ReservationStatus.CANCELLED]
                    )
                customer = random.choice(customers)
                reservations.append(
                    Reservation(
                        reference=_unique_reference(db),
                        business_id=business.id,
                        customer_id=customer.id,
                        party_size=random.choice([2, 2, 3, 4, 4, 5, 6, 8]),
                        reserved_at=local,
                        duration_minutes=90,
                        status=status,
                        source=ReservationSource.DEMO_SEED,
                        confirmed_at=local - timedelta(days=1) if status == ReservationStatus.CONFIRMED else None,
                        cancelled_at=local - timedelta(hours=3) if status == ReservationStatus.CANCELLED else None,
                        completed_at=local + timedelta(hours=2) if status == ReservationStatus.COMPLETED else None,
                    )
                )
        db.add_all(reservations)
        db.flush()

        # Sample conversations tied to some customers.
        outcomes = [ConversationOutcome.BOOKING_CREATED] * 5 + [
            ConversationOutcome.BOOKING_MODIFIED,
            ConversationOutcome.BOOKING_CANCELLED,
            ConversationOutcome.INFORMATION,
            ConversationOutcome.UNRESOLVED,
        ]
        for index in range(18):
            customer = random.choice(customers)
            language = customer.preferred_language
            started = now - timedelta(days=random.randint(0, 13), hours=random.randint(0, 8))
            n_messages = random.choice([6, 8, 10])
            conversation = Conversation(
                session_id=f"seed_{index}_{random.randint(1000, 9999)}",
                business_id=business.id,
                customer_id=customer.id,
                mode="demo" if random.random() < 0.7 else "live",
                provider="builtin" if random.random() < 0.7 else "openai",
                language=language,
                status="completed",
                outcome=random.choice(outcomes),
                started_at=started,
                ended_at=started + timedelta(minutes=random.randint(2, 9)),
                duration_seconds=random.randint(120, 540),
                message_count=n_messages,
            )
            db.add(conversation)
            db.flush()
            for seq in range(n_messages):
                if seq % 2 == 0:
                    content = random.choice(GREETINGS).format(
                        n=random.choice([2, 4, 6]),
                        day=random.choice(["tomorrow", "on Friday", "this weekend"]),
                        t=random.choice(["7 PM", "8 PM"]),
                    )
                    db.add(
                        ConversationMessage(
                            conversation_id=conversation.id,
                            role="user",
                            content=content,
                            language=language,
                            sequence=seq,
                            created_at=started + timedelta(seconds=seq * 20),
                        )
                    )
                else:
                    content = random.choice(ASSISTANT_EN if language == "en" else ASSISTANT_FA)
                    db.add(
                        ConversationMessage(
                            conversation_id=conversation.id,
                            role="assistant",
                            content=content,
                            language=language,
                            sequence=seq,
                            latency_ms=random.randint(420, 1400),
                            created_at=started + timedelta(seconds=seq * 20 + 3),
                        )
                    )
            conversation.message_count = n_messages

        db.commit()
        logger.info(
            "demo seed complete: %s customers, %s reservations, 18 conversations",
            len(customers),
            len(reservations),
        )
    finally:
        db.close()


def _unique_reference(db) -> str:
    from app.core.security import new_booking_reference

    while True:
        reference = new_booking_reference()
        exists = db.query(Reservation).filter(Reservation.reference == reference).first()
        if exists is None:
            return reference


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed demo data for VoxBooking AI")
    parser.add_argument("--reset", action="store_true", help="remove previous demo data first")
    args = parser.parse_args()
    configure_logging(get_settings())
    if get_settings().is_production:
        sys.exit("refusing to seed demo data in production")
    seed(reset=args.reset)
