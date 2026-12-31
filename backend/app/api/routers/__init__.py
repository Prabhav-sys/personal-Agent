"""API routers."""

from fastapi import APIRouter

from app.api.routers import (
    chat,
    health,
    pipeline,
    research,
    scripts,
    settings,
    topics,
)

api_router = APIRouter()
api_router.include_router(health.router, prefix="/api/v1")
api_router.include_router(settings.router, prefix="/api/v1")
api_router.include_router(pipeline.router, prefix="/api/v1")
api_router.include_router(topics.router, prefix="/api/v1")
api_router.include_router(scripts.router, prefix="/api/v1")
api_router.include_router(research.router, prefix="/api/v1")
api_router.include_router(chat.router, prefix="/api/v1")

__all__ = ["api_router"]
