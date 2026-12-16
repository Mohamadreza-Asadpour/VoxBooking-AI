"""Router aggregation."""

from fastapi import APIRouter

from app.api.chat import router as chat_router
from app.api.conversations import router as conversations_router
from app.api.customers import router as customers_router
from app.api.health import router as health_router
from app.api.insights import router as insights_router
from app.api.providers import router as providers_router
from app.api.reservations import router as reservations_router
from app.api.settings import router as settings_router
from app.api.support import router as support_router
from app.api.voice import router as voice_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/api/v1")
api_router.include_router(insights_router, prefix="/api/v1")
api_router.include_router(providers_router, prefix="/api/v1")
api_router.include_router(settings_router, prefix="/api/v1")
api_router.include_router(support_router, prefix="/api/v1")
api_router.include_router(chat_router, prefix="/api/v1")
api_router.include_router(reservations_router, prefix="/api/v1")
api_router.include_router(customers_router, prefix="/api/v1")
api_router.include_router(conversations_router, prefix="/api/v1")
api_router.include_router(voice_router, prefix="/api/v1")

__all__ = ["api_router"]
