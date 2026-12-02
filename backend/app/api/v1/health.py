"""Public healthcheck endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def healthcheck(
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return public service and database readiness without leaking secrets."""
    await db.execute(text("SELECT 1"))
    return HealthResponse(
        status="ok",
        db="ok",
        ai_provider_mode=settings.ai_provider_mode,
        registration_mode=settings.registration_mode,
        version=settings.app_version,
    )
