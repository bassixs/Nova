"""FastAPI dependencies for authentication and workspace isolation."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import hash_session_token
from app.db.models import User, UserSession, Workspace, WorkspaceMember
from app.db.session import get_db


@dataclass(slots=True)
class AuthContext:
    """Authenticated user and active session."""

    user: User
    session: UserSession


@dataclass(slots=True)
class WorkspaceContext:
    """Authenticated user, target workspace, and verified membership."""

    user: User
    workspace: Workspace
    member: WorkspaceMember


async def get_auth_context(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Validate opaque novalab_session cookie against user_sessions."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Требуется аутентификация.",
        )

    token_hash = hash_session_token(raw_token, settings.session_secret)
    now = datetime.now(UTC)

    row = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == token_hash)
        )
    ).one_or_none()

    if row is None:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Сессия недействительна.",
        )

    user_session, user = row
    if user_session.revoked_at is not None or user_session.expires_at <= now:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Сессия истекла или отозвана.",
        )
    if not user.is_active:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Учётная запись заблокирована.",
        )

    return AuthContext(user=user, session=user_session)


async def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    """Return currently authenticated active user."""
    return auth.user


async def require_workspace_member(
    workspace_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceContext:
    """Enforce strict backend workspace membership check."""
    row = (
        await db.execute(
            select(Workspace, WorkspaceMember)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(
                Workspace.id == workspace_id,
                Workspace.is_active.is_(True),
                WorkspaceMember.user_id == user.id,
            )
        )
    ).one_or_none()

    if row is None:
        raise AppError(
            status_code=403,
            code="FORBIDDEN_WORKSPACE",
            message="Нет доступа к указанному рабочему пространству.",
        )

    workspace, member = row
    return WorkspaceContext(user=user, workspace=workspace, member=member)


async def require_workspace_admin(
    ctx: WorkspaceContext = Depends(require_workspace_member),
) -> WorkspaceContext:
    """Enforce admin role inside the verified workspace."""
    if ctx.member.role != "admin":
        raise AppError(
            status_code=403,
            code="FORBIDDEN_ROLE",
            message="Требуются права администратора рабочего пространства.",
        )
    return ctx
