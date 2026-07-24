"""Service health endpoints."""

from fastapi import APIRouter, status

from backend.config.settings import get_settings

router = APIRouter()


@router.get("/health", status_code=status.HTTP_200_OK, summary="Check service health")
async def health_check() -> dict[str, str]:
    """Return a lightweight liveness response."""
    settings = get_settings()
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }
