"""Idempotent database seed logic for system_limits, Model Registry, and superadmin."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password
from app.db.models import ModelRecord, SystemLimits, User, Workspace, WorkspaceMember

DEFAULT_MODELS: tuple[dict[str, Any], ...] = (
    {
        "code": "gpt-4o-mini",
        "display_name": "GPT-4o mini",
        "provider": "aitunnel",
        "provider_model_id": "gpt-4o-mini",
        "modality": "text",
        "input_price_per_1m_rub": Decimal("15.000000"),
        "output_price_per_1m_rub": Decimal("60.000000"),
        "unit_price_rub": Decimal("0.0000"),
        "max_context_tokens": 128000,
        "is_enabled": True,
        "is_stretch_goal": False,
        "sort_order": 10,
    },
    {
        "code": "claude-3.5-haiku",
        "display_name": "Claude 3.5 Haiku",
        "provider": "aitunnel",
        "provider_model_id": "claude-3.5-haiku",
        "modality": "text",
        "input_price_per_1m_rub": Decimal("80.000000"),
        "output_price_per_1m_rub": Decimal("400.000000"),
        "unit_price_rub": Decimal("0.0000"),
        "max_context_tokens": 200000,
        "is_enabled": True,
        "is_stretch_goal": False,
        "sort_order": 20,
    },
    {
        "code": "gemini-2.5-flash",
        "display_name": "Gemini 2.5 Flash",
        "provider": "aitunnel",
        "provider_model_id": "gemini-2.5-flash",
        "modality": "text",
        "input_price_per_1m_rub": Decimal("15.000000"),
        "output_price_per_1m_rub": Decimal("60.000000"),
        "unit_price_rub": Decimal("0.0000"),
        "max_context_tokens": 1000000,
        "is_enabled": True,
        "is_stretch_goal": False,
        "sort_order": 30,
    },
    {
        "code": "deepseek-chat",
        "display_name": "DeepSeek V3",
        "provider": "aitunnel",
        "provider_model_id": "deepseek-chat",
        "modality": "text",
        "input_price_per_1m_rub": Decimal("27.000000"),
        "output_price_per_1m_rub": Decimal("110.000000"),
        "unit_price_rub": Decimal("0.0000"),
        "max_context_tokens": 64000,
        "is_enabled": True,
        "is_stretch_goal": False,
        "sort_order": 40,
    },
    {
        "code": "flux-schnell",
        "display_name": "FLUX.1 Schnell",
        "provider": "aitunnel",
        "provider_model_id": "flux-schnell",
        "modality": "image",
        "input_price_per_1m_rub": Decimal("0.000000"),
        "output_price_per_1m_rub": Decimal("0.000000"),
        "unit_price_rub": Decimal("1.5000"),
        "max_context_tokens": 4096,
        "is_enabled": True,
        "is_stretch_goal": False,
        "sort_order": 110,
    },
    {
        "code": "gpt-image-1",
        "display_name": "GPT Image 1",
        "provider": "aitunnel",
        "provider_model_id": "gpt-image-1",
        "modality": "image",
        "input_price_per_1m_rub": Decimal("0.000000"),
        "output_price_per_1m_rub": Decimal("0.000000"),
        "unit_price_rub": Decimal("4.5000"),
        "max_context_tokens": 4096,
        "is_enabled": True,
        "is_stretch_goal": False,
        "sort_order": 120,
    },
    {
        "code": "kling-v1-standard",
        "display_name": "Kling v1 Standard (Video Stretch)",
        "provider": "aitunnel",
        "provider_model_id": "kling-v1-standard",
        "modality": "video",
        "input_price_per_1m_rub": Decimal("0.000000"),
        "output_price_per_1m_rub": Decimal("0.000000"),
        "unit_price_rub": Decimal("35.0000"),
        "max_context_tokens": 2048,
        "is_enabled": False,
        "is_stretch_goal": True,
        "sort_order": 200,
    },
)


async def seed_database(session: AsyncSession, settings: Settings) -> dict[str, Any]:
    """Idempotently populate system_limits, Model Registry, and initial superadmin."""
    created_system_limits = False
    limits = await session.get(SystemLimits, 1)
    if limits is None:
        limits = SystemLimits(
            id=1,
            global_budget_cap_rub=Decimal("2500.0000"),
            default_workspace_monthly_limit_rub=Decimal("500.0000"),
            default_user_daily_limit_rub=Decimal("100.0000"),
            video_max_generations=10,
            video_feature_enabled=False,
            emergency_stop=False,
        )
        session.add(limits)
        created_system_limits = True

    existing_codes = set(
        (await session.execute(select(ModelRecord.code))).scalars().all()
    )
    models_created = 0
    for spec in DEFAULT_MODELS:
        if spec["code"] not in existing_codes:
            session.add(ModelRecord(**spec))
            models_created += 1

    admin_login = settings.seed_admin_login.strip().lower()
    if not admin_login:
        raise ValueError("SEED_ADMIN_LOGIN must not be empty")
    if not settings.seed_admin_password:
        raise ValueError("SEED_ADMIN_PASSWORD must not be empty")

    admin_created = False
    admin = (
        await session.execute(select(User).where(User.login == admin_login))
    ).scalar_one_or_none()

    if admin is None:
        admin = User(
            login=admin_login,
            display_name="Administrator",
            password_hash=hash_password(settings.seed_admin_password),
            is_superadmin=True,
            is_active=True,
        )
        session.add(admin)
        await session.flush()
        admin_created = True
    elif not admin.is_superadmin:
        admin.is_superadmin = True

    personal_ws = (
        await session.execute(
            select(Workspace).where(
                Workspace.owner_user_id == admin.id,
                Workspace.type == "personal",
            )
        )
    ).scalar_one_or_none()

    workspace_created = False
    if personal_ws is None:
        personal_ws = Workspace(
            name="Personal",
            type="personal",
            owner_user_id=admin.id,
            is_active=True,
        )
        session.add(personal_ws)
        await session.flush()
        workspace_created = True

    membership = (
        await session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == personal_ws.id,
                WorkspaceMember.user_id == admin.id,
            )
        )
    ).scalar_one_or_none()

    if membership is None:
        session.add(
            WorkspaceMember(
                workspace_id=personal_ws.id,
                user_id=admin.id,
                role="admin",
            )
        )

    await session.commit()

    return {
        "system_limits_created": created_system_limits,
        "models_created": models_created,
        "admin_created": admin_created,
        "personal_workspace_created": workspace_created,
    }
