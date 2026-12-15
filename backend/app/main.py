"""VoxBooking AI — FastAPI application factory and entrypoint.

Run locally:
    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.api.error_handlers import register_error_handlers
from app.api.rate_limit import RateLimitMiddleware
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.database.session import get_manager

logger = get_logger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

DEFAULT_DEV_ORIGINS = [
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    fatal = settings.validate_production_safety()
    if fatal:
        raise RuntimeError("refusing to start with unsafe production configuration: " + "; ".join(fatal))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        manager = get_manager()
        if settings.is_production:
            if not manager.healthcheck():
                raise RuntimeError("database unreachable at startup")
            logger.info("production startup: migrations are managed by Alembic")
        else:
            manager.create_all()
            manager.seed_defaults(settings)
            logger.info("development startup: schema created and defaults seeded")
        logger.info(
            "VoxBooking AI ready (environment=%s mode=%s)",
            settings.environment,
            "demo" if settings.demo_mode else "live",
        )
        yield
        manager.engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Intelligent real-time voice booking & CRM platform. "
            "Runs honestly in Demo Mode without provider credentials."
        ),
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    origins = settings.cors_origins or (DEFAULT_DEV_ORIGINS if not settings.is_production else [])
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Admin-Token"],
        )
    elif settings.is_production:
        logger.warning("VOXBOOKING_CORS_ORIGINS is empty in production — browser calls will fail")

    app.add_middleware(RateLimitMiddleware, settings=settings)
    register_error_handlers(app)
    app.include_router(api_router)

    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
        logger.info("serving frontend from %s", FRONTEND_DIR)

    return app


app = create_app()


__all__ = ["app", "create_app"]
