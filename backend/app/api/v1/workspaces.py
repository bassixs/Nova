"""Workspaces, members, invites, limits, and usage dashboard endpoints."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_current_user,
    require_workspace_admin,
    require_workspace_member,
)
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_db
from app.schemas.workspace import (
    InviteCreateRequest,
    InviteCreateResponse,
    InviteListResponse,
    MemberListResponse,
    MemberResponse,
    MemberUpdateRequest,
    WorkspaceCreateRequest,
    WorkspaceLimitsUpdateRequest,
    WorkspaceListResponse,
    WorkspaceResponse,
    WorkspaceUsageResponse,
)
from app.services.circuit_breaker import get_workspace_usage_dashboard
from app.services.workspace import (
    accept_workspace_invite,
    create_organization_workspace,
    create_workspace_invite,
    list_user_workspaces,
    list_workspace_invites,
    list_workspace_members,
    remove_workspace_member,
    revoke_workspace_invite,
    update_workspace_limits,
    update_workspace_member,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])
invites_router = APIRouter(prefix="/invites", tags=["invites"])


@router.get("", response_model=WorkspaceListResponse)
async def get_workspaces(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceListResponse:
    """List workspaces for the authenticated user."""
    items = await list_user_workspaces(db, user=user)
    return WorkspaceListResponse(items=items)


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def post_workspace(
    payload: WorkspaceCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Create a new organization workspace."""
    return await create_organization_workspace(db, user=user, name=payload.name)


@router.get("/{workspace_id}/members", response_model=MemberListResponse)
async def get_members(
    ctx: WorkspaceContext = Depends(require_workspace_member),
    db: AsyncSession = Depends(get_db),
) -> MemberListResponse:
    """List members of a workspace."""
    items = await list_workspace_members(db, workspace_id=ctx.workspace.id)
    return MemberListResponse(items=items)


@router.patch("/{workspace_id}/members/{user_id}", response_model=MemberResponse)
async def patch_member(
    user_id: uuid.UUID,
    payload: MemberUpdateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> MemberResponse:
    """Update member role or limit override (Admin only)."""
    return await update_workspace_member(
        db,
        workspace=ctx.workspace,
        target_user_id=user_id,
        payload=payload,
    )


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_member(
    user_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove member from organization workspace (Admin only)."""
    await remove_workspace_member(db, workspace=ctx.workspace, target_user_id=user_id)


@router.post(
    "/{workspace_id}/invites",
    response_model=InviteCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_invite(
    payload: InviteCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> InviteCreateResponse:
    """Create an organization invite (Admin only)."""
    return await create_workspace_invite(
        db,
        workspace=ctx.workspace,
        created_by=ctx.user,
        payload=payload,
    )


@router.get("/{workspace_id}/invites", response_model=InviteListResponse)
async def get_invites(
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> InviteListResponse:
    """List invites for a workspace without raw tokens (Admin only)."""
    items = await list_workspace_invites(db, workspace_id=ctx.workspace.id)
    return InviteListResponse(items=items)


@router.delete("/{workspace_id}/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invite(
    invite_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke a workspace invite (Admin only)."""
    await revoke_workspace_invite(db, workspace_id=ctx.workspace.id, invite_id=invite_id)


@invites_router.post("/{token}/accept", response_model=WorkspaceResponse)
async def post_accept_invite(
    token: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Accept an organization invite as an authenticated user."""
    return await accept_workspace_invite(db, user=user, raw_token=token)


@router.get("/{workspace_id}/usage", response_model=WorkspaceUsageResponse)
async def get_usage(
    period: Literal["current_month"] = Query(default="current_month"),
    ctx: WorkspaceContext = Depends(require_workspace_member),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WorkspaceUsageResponse:
    """Get workspace usage dashboard filtered by active AI_PROVIDER_MODE."""
    return await get_workspace_usage_dashboard(
        db,
        workspace=ctx.workspace,
        member=ctx.member,
        user=ctx.user,
        provider_mode=settings.ai_provider_mode,
        period=period,
        stale_minutes=settings.reservation_stale_minutes,
    )


@router.patch("/{workspace_id}/limits", response_model=WorkspaceResponse)
async def patch_limits(
    payload: WorkspaceLimitsUpdateRequest,
    ctx: WorkspaceContext = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    """Update workspace monthly_limit_rub (Admin only, <= global_budget_cap_rub)."""
    return await update_workspace_limits(
        db,
        workspace=ctx.workspace,
        member=ctx.member,
        monthly_limit_rub=payload.monthly_limit_rub,
    )
