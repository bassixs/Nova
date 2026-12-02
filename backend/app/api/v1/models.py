"""Model Registry listing endpoint (/api/v1/models)."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models import ModelRecord, SystemLimits, User
from app.db.session import get_db
from app.schemas.workspace import ModelItemResponse, ModelListResponse

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelListResponse)
async def list_models(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ModelListResponse:
    """Return enabled models from Model Registry, hiding Stretch Goal video when gated."""
    limits = await db.get(SystemLimits, 1)
    video_enabled = bool(limits.video_feature_enabled) if limits is not None else False

    stmt = select(ModelRecord).where(ModelRecord.is_enabled.is_(True))
    if not video_enabled:
        stmt = stmt.where(
            ModelRecord.is_stretch_goal.is_(False),
            ModelRecord.modality != "video",
        )
    stmt = stmt.order_by(ModelRecord.sort_order.asc(), ModelRecord.code.asc())

    rows = (await db.execute(stmt)).scalars().all()
    return ModelListResponse(
        items=[
            ModelItemResponse(
                id=m.id,
                code=m.code,
                display_name=m.display_name,
                modality=m.modality,
                max_context_tokens=m.max_context_tokens,
                input_price_per_1m_rub=m.input_price_per_1m_rub,
                output_price_per_1m_rub=m.output_price_per_1m_rub,
                unit_price_rub=m.unit_price_rub,
            )
            for m in rows
        ]
    )
