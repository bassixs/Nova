"""Tests for healthcheck, Alembic schema, idempotent seed, and Model Registry."""

from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import ModelRecord, SystemLimits, User, Workspace, WorkspaceMember
from app.services.seed import seed_database


async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data == {
        "status": "ok",
        "db": "ok",
        "ai_provider_mode": "mock",
        "registration_mode": "invite_only",
        "version": "0.1.0",
    }


async def test_all_11_tables_created_by_alembic(db_session: AsyncSession) -> None:
    result = await db_session.execute(
        text(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename != 'alembic_version'"
        )
    )
    tables = {row[0] for row in result.all()}
    expected = {
        "users",
        "user_sessions",
        "workspaces",
        "workspace_members",
        "invites",
        "models",
        "chats",
        "messages",
        "images",
        "usage_ledger",
        "system_limits",
    }
    assert expected.issubset(tables)


async def test_seed_is_idempotent_and_sets_defaults(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    # Run seed a second time (first run happened in fixture)
    second = await seed_database(db_session, test_settings)
    assert second == {
        "system_limits_created": False,
        "models_created": 0,
        "admin_created": False,
        "personal_workspace_created": False,
    }

    limits = await db_session.get(SystemLimits, 1)
    assert limits is not None
    assert limits.global_budget_cap_rub == Decimal("2500.0000")
    assert limits.video_feature_enabled is False
    assert limits.emergency_stop is False

    admin = (
        await db_session.execute(
            select(User).where(User.login == test_settings.seed_admin_login.lower())
        )
    ).scalar_one()
    assert admin.is_superadmin is True

    ws_count = (
        await db_session.execute(
            select(func.count(Workspace.id)).where(Workspace.owner_user_id == admin.id)
        )
    ).scalar_one()
    assert ws_count == 1

    member_count = (
        await db_session.execute(
            select(func.count(WorkspaceMember.id)).where(WorkspaceMember.user_id == admin.id)
        )
    ).scalar_one()
    assert member_count == 1

    models = (await db_session.execute(select(ModelRecord))).scalars().all()
    assert len(models) == 7
    video_models = [m for m in models if m.modality == "video"]
    assert len(video_models) == 1
    assert video_models[0].is_stretch_goal is True
    assert video_models[0].is_enabled is False


@pytest.mark.asyncio
async def test_models_endpoint_requires_auth_and_hides_stretch_video(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    unauth = await client.get("/api/v1/models")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "UNAUTHORIZED"

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "login": test_settings.seed_admin_login,
            "password": test_settings.seed_admin_password,
        },
    )
    assert login_resp.status_code == 200

    resp = await client.get("/api/v1/models")
    assert resp.status_code == 200
    items = resp.json()["items"]
    codes = [m["code"] for m in items]
    assert "gpt-4o-mini" in codes
    assert "flux-schnell" in codes
    assert "kling-v1-standard" not in codes
    assert len(items) == 6
