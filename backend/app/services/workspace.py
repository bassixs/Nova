"""Workspace, membership, invite, and limit management services."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import generate_invite_token, hash_invite_token
from app.db.models import Invite, SystemLimits, User, Workspace, WorkspaceMember
from app.schemas.common import format_rub, quantize_rub
from app.schemas.workspace import (
    InviteCreateRequest,
    InviteCreateResponse,
    InviteItemResponse,
    MemberResponse,
    MemberUpdateRequest,
    WorkspaceResponse,
)


async def _get_default_workspace_limit(session: AsyncSession) -> Decimal:
    limits = await session.get(SystemLimits, 1)
    if limits is None:
        return Decimal("500.0000")
    return quantize_rub(limits.default_workspace_monthly_limit_rub)


def _to_workspace_response(
    workspace: Workspace,
    role: str,
    default_limit_rub: Decimal,
) -> WorkspaceResponse:
    effective_limit = (
        quantize_rub(workspace.monthly_limit_rub)
        if workspace.monthly_limit_rub is not None
        else default_limit_rub
    )
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        type=workspace.type,
        role=role,
        monthly_limit_rub=effective_limit,
        created_at=workspace.created_at,
    )


async def list_user_workspaces(
    session: AsyncSession,
    *,
    user: User,
) -> list[WorkspaceResponse]:
    """Return all active workspaces where the user is a member."""
    default_limit = await _get_default_workspace_limit(session)
    rows = (
        await session.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(
                WorkspaceMember.user_id == user.id,
                Workspace.is_active.is_(True),
            )
            .order_by(Workspace.created_at.asc())
        )
    ).all()
    return [_to_workspace_response(ws, role, default_limit) for ws, role in rows]


async def create_organization_workspace(
    session: AsyncSession,
    *,
    user: User,
    name: str,
) -> WorkspaceResponse:
    """Create an organization workspace and assign creator as admin."""
    default_limit = await _get_default_workspace_limit(session)
    ws = Workspace(
        name=name.strip(),
        type="organization",
        owner_user_id=user.id,
        is_active=True,
    )
    session.add(ws)
    await session.flush()

    session.add(
        WorkspaceMember(
            workspace_id=ws.id,
            user_id=user.id,
            role="admin",
        )
    )
    await session.commit()
    await session.refresh(ws)
    return _to_workspace_response(ws, "admin", default_limit)


async def list_workspace_members(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[MemberResponse]:
    """List all members of a workspace."""
    rows = (
        await session.execute(
            select(WorkspaceMember, User)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .order_by(WorkspaceMember.joined_at.asc())
        )
    ).all()
    return [
        MemberResponse(
            user_id=user.id,
            login=user.login,
            display_name=user.display_name,
            role=member.role,
            user_limit_override_rub=(
                quantize_rub(member.user_limit_override_rub)
                if member.user_limit_override_rub is not None
                else None
            ),
            joined_at=member.joined_at,
        )
        for member, user in rows
    ]


async def _count_workspace_admins(session: AsyncSession, workspace_id: uuid.UUID) -> int:
    count = (
        await session.execute(
            select(func.count(WorkspaceMember.id)).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.role == "admin",
            )
        )
    ).scalar_one()
    return int(count)


async def update_workspace_member(
    session: AsyncSession,
    *,
    workspace: Workspace,
    target_user_id: uuid.UUID,
    payload: MemberUpdateRequest,
) -> MemberResponse:
    """Update member role and/or per-workspace daily limit override."""
    row = (
        await session.execute(
            select(WorkspaceMember, User)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == target_user_id,
            )
            .with_for_update()
        )
    ).one_or_none()
    if row is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            message="Участник пространства не найден.",
        )

    member, target_user = row

    if payload.role is not None and payload.role != member.role:
        if workspace.type == "personal":
            raise AppError(
                status_code=409,
                code="CONFLICT",
                message="Нельзя изменить роль в Personal-пространстве.",
            )
        if member.role == "admin" and payload.role == "member":
            if await _count_workspace_admins(session, workspace.id) <= 1:
                raise AppError(
                    status_code=409,
                    code="CONFLICT",
                    message="Нельзя понизить единственного администратора пространства.",
                )
        member.role = payload.role

    if "user_limit_override_rub" in payload.model_fields_set:
        member.user_limit_override_rub = (
            quantize_rub(payload.user_limit_override_rub)
            if payload.user_limit_override_rub is not None
            else None
        )

    await session.commit()
    await session.refresh(member)

    return MemberResponse(
        user_id=target_user.id,
        login=target_user.login,
        display_name=target_user.display_name,
        role=member.role,
        user_limit_override_rub=(
            quantize_rub(member.user_limit_override_rub)
            if member.user_limit_override_rub is not None
            else None
        ),
        joined_at=member.joined_at,
    )


async def remove_workspace_member(
    session: AsyncSession,
    *,
    workspace: Workspace,
    target_user_id: uuid.UUID,
) -> None:
    """Remove a member from an organization workspace (cannot remove the last admin)."""
    if workspace.type != "organization":
        raise AppError(
            status_code=409,
            code="CONFLICT",
            message="Удаление участников доступно только для Organization-пространств.",
        )

    member = (
        await session.execute(
            select(WorkspaceMember)
            .where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == target_user_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if member is None:
        raise AppError(
            status_code=404,
            code="NOT_FOUND",
            message="Участник пространства не найден.",
        )

    if member.role == "admin" and await _count_workspace_admins(session, workspace.id) <= 1:
        raise AppError(
            status_code=409,
            code="CONFLICT",
            message="Нельзя удалить единственного администратора пространства.",
        )

    await session.delete(member)
    await session.commit()


async def create_workspace_invite(
    session: AsyncSession,
    *,
    workspace: Workspace,
    created_by: User,
    payload: InviteCreateRequest,
) -> InviteCreateResponse:
    """Create a one-time-visible invite for an Organization workspace."""
    if workspace.type != "organization":
        raise AppError(
            status_code=409,
            code="CONFLICT",
            message="Приглашения можно создавать только для Organization-пространств.",
        )

    raw_token = generate_invite_token()
    expires_at = datetime.now(UTC) + timedelta(hours=payload.expires_in_hours)

    invite = Invite(
        workspace_id=workspace.id,
        created_by_user_id=created_by.id,
        token_hash=hash_invite_token(raw_token),
        role=payload.role,
        max_uses=payload.max_uses,
        used_count=0,
        expires_at=expires_at,
    )
    session.add(invite)
    await session.commit()
    await session.refresh(invite)

    return InviteCreateResponse(
        id=invite.id,
        invite_token=raw_token,
        role=invite.role,
        max_uses=invite.max_uses,
        used_count=invite.used_count,
        expires_at=invite.expires_at,
    )


async def list_workspace_invites(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[InviteItemResponse]:
    """List workspace invites without exposing raw tokens or hashes."""
    rows = (
        await session.execute(
            select(Invite)
            .where(Invite.workspace_id == workspace_id)
            .order_by(Invite.created_at.desc())
        )
    ).scalars().all()
    return [
        InviteItemResponse(
            id=inv.id,
            role=inv.role,
            max_uses=inv.max_uses,
            used_count=inv.used_count,
            expires_at=inv.expires_at,
            revoked_at=inv.revoked_at,
        )
        for inv in rows
    ]


async def revoke_workspace_invite(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    invite_id: uuid.UUID,
) -> None:
    """Revoke an invite belonging strictly to workspace_id."""
    invite = (
        await session.execute(
            select(Invite).where(
                Invite.id == invite_id,
                Invite.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if invite is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Приглашение не найдено.")

    if invite.revoked_at is None:
        invite.revoked_at = datetime.now(UTC)
        await session.commit()


async def accept_workspace_invite(
    session: AsyncSession,
    *,
    user: User,
    raw_token: str,
) -> WorkspaceResponse:
    """Accept an organization invite for an authenticated user."""
    now = datetime.now(UTC)
    token_hash = hash_invite_token(raw_token.strip())

    invite = (
        await session.execute(
            select(Invite).where(Invite.token_hash == token_hash).with_for_update()
        )
    ).scalar_one_or_none()

    if invite is None or invite.revoked_at is not None:
        raise AppError(
            status_code=403,
            code="INVITE_INVALID",
            message="Приглашение недействительно или отозвано.",
        )
    if invite.expires_at <= now:
        raise AppError(
            status_code=403,
            code="INVITE_EXPIRED",
            message="Срок действия приглашения истёк.",
        )

    workspace = await session.get(Workspace, invite.workspace_id)
    if workspace is None or not workspace.is_active:
        raise AppError(
            status_code=403,
            code="INVITE_INVALID",
            message="Целевое пространство недоступно.",
        )

    existing_member = (
        await session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing_member is not None:
        raise AppError(
            status_code=409,
            code="CONFLICT",
            message="Вы уже являетесь участником данного пространства.",
        )

    if invite.used_count >= invite.max_uses:
        raise AppError(
            status_code=403,
            code="INVITE_EXPIRED",
            message="Лимит использований приглашения исчерпан.",
        )

    invite.used_count += 1
    session.add(
        WorkspaceMember(
            workspace_id=workspace.id,
            user_id=user.id,
            role=invite.role,
        )
    )
    await session.commit()

    default_limit = await _get_default_workspace_limit(session)
    return _to_workspace_response(workspace, invite.role, default_limit)


async def update_workspace_limits(
    session: AsyncSession,
    *,
    workspace: Workspace,
    member: WorkspaceMember,
    monthly_limit_rub: Decimal,
) -> WorkspaceResponse:
    """Update workspace monthly quota (must not exceed global_budget_cap_rub)."""
    limits = await session.get(SystemLimits, 1)
    if limits is None:
        raise AppError(
            status_code=503,
            code="EMERGENCY_STOP_ACTIVE",
            message="Конфигурация лимитов платформы не инициализирована.",
        )

    new_limit = quantize_rub(monthly_limit_rub)
    global_cap = quantize_rub(limits.global_budget_cap_rub)
    if new_limit > global_cap:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Месячный лимит пространства не может превышать глобальный потолок платформы.",
            details={"global_budget_cap_rub": format_rub(global_cap)},
        )

    workspace.monthly_limit_rub = new_limit
    await session.commit()
    await session.refresh(workspace)
    default_limit = quantize_rub(limits.default_workspace_monthly_limit_rub)
    return _to_workspace_response(workspace, member.role, default_limit)
