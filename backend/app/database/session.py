"""SQLAlchemy engine/session management and schema initialisation.

* Local development and tests run on SQLite (zero setup).
* Production runs on PostgreSQL through the same session interface.
* ``init_database`` creates tables and seeds the default business — used for
  local dev and tests; production uses Alembic migrations instead.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.database.base import Base, utcnow

logger = get_logger(__name__)


def _sqlite_url(url: str) -> str:
    if url.startswith("sqlite:///") and ":///" in url:
        path = url.replace("sqlite:///", "", 1)
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
    return url


def create_db_engine(settings: Settings | None = None) -> Engine:
    settings = settings or get_settings()
    url = _sqlite_url(settings.database_url)
    is_sqlite = url.startswith("sqlite")
    engine_kwargs: dict = {"pool_pre_ping": True}
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
        engine_kwargs.pop("pool_pre_ping")
    else:
        engine_kwargs["pool_size"] = 10
        engine_kwargs["max_overflow"] = 20
    return create_engine(url, **engine_kwargs)


class DatabaseSessionManager:
    """Owns the engine and session factory for one application process."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.engine: Engine = create_db_engine(self.settings)
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False, class_=Session)

    def session(self) -> Session:
        return self.session_factory()

    def scoped_dependency(self) -> Generator[Session, None, None]:
        """FastAPI dependency: one session per request, always closed."""
        db = self.session_factory()
        try:
            yield db
        finally:
            db.close()

    def healthcheck(self) -> bool:
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def create_all(self) -> None:
        import app.models  # noqa: F401 - register models on Base

        Base.metadata.create_all(self.engine)

    def seed_defaults(self, settings: Settings | None = None) -> None:
        """Idempotently create the default business row and its settings."""
        from app.models import Business, BusinessSettings

        settings = settings or self.settings
        with self.session_factory() as db:
            existing = db.query(Business).first()
            if existing is None:
                business = Business(
                    name=settings.business_name,
                    industry="restaurant",
                    email="reservations@voxbooking.example",
                    phone="+1 (555) 010-2030",
                    timezone=settings.business_timezone,
                    address="128 Harbor Avenue, Suite 4",
                )
                db.add(business)
                db.flush()
                db.add(BusinessSettings(business_id=business.id))
                created = True
            else:
                business = existing
                created = False
            db.commit()
            logger.info("database seed complete (business_id=%s created=%s)", business.id, created)


_manager: DatabaseSessionManager | None = None


def get_manager() -> DatabaseSessionManager:
    global _manager
    if _manager is None:
        _manager = DatabaseSessionManager()
    return _manager


def reset_manager() -> None:
    """Drop the cached manager (used by tests to swap engines)."""
    global _manager
    if _manager is not None:
        _manager.engine.dispose()
    _manager = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency bound to the cached manager."""
    yield from get_manager().scoped_dependency()


def init_database(settings: Settings | None = None) -> DatabaseSessionManager:
    """Create tables + defaults. Dev/test convenience; production uses Alembic."""
    manager = get_manager()
    manager.create_all()
    manager.seed_defaults(settings)
    logger.info("database initialised at %s", utcnow().isoformat())
    return manager
