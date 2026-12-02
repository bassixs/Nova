"""Authentication, invite-only registration, and server session management."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    constant_time_equals,
    generate_session_token,
    hash_invite_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.db.models import Invite, User, UserSession, Workspace, WorkspaceMember
from app.schemas.auth import (
    AuthMeResponse,
    LoginRequest,
    RegisterRequest,
    UserSummary,
    WorkspaceSummary,
)
from app.services.circuit_breaker import get_user_limits_summary


async def build_auth_me_response(
    session: AsyncSession,
    *,
    user: User,
    settings: Settings,
) -> AuthMeResponse:
    """Build /auth/me payload with workspaces and current quota summary."""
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

    workspaces = [
        WorkspaceSummary(
            id=ws.id,
            name=ws.name,
            type=ws.type,
            role=role,
        )
        for ws, role in rows
    ]

    limits_summary = await get_user_limits_summary(
        session,
        user=user,
        provider_mode=settings.ai_provider_mode,
        stale_minutes=settings.reservation_stale_minutes,
    )

    return AuthMeResponse(
        user=UserSummary(
            id=user.id,
            login=user.login,
            display_name=user.display_name,
            is_superadmin=user.is_superadmin,
        ),
        workspaces=workspaces,
        limits_summary=limits_summary,
    )


async def _create_session_for_user(
    session: AsyncSession,
    *,
    user: User,
    settings: Settings,
) -> str:
    raw_token = generate_session_token()
    now = datetime.now(UTC)
    session_row = UserSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token, settings.session_secret),
        expires_at=now + timedelta(seconds=settings.session_ttl_seconds),
    )
    session.add(session_row)
    await session.flush()
    return raw_token


async def register_user(
    session: AsyncSession,
    *,
    payload: RegisterRequest,
    settings: Settings,
) -> tuple[AuthMeResponse, str]:
    """Register a user strictly honoring REGISTRATION_MODE=invite_only."""
    normalized_login = payload.login.strip().lower()
    alpha_code = payload.alpha_invite_code.strip() if payload.alpha_invite_code else None
    raw_invite_token = payload.invite_token.strip() if payload.invite_token else None
    now = datetime.now(UTC)

    invite_row: Invite | None = None

    if settings.registration_mode == "invite_only":
        if not alpha_code and not raw_invite_token:
            raise AppError(
                status_code=403,
                code="REGISTRATION_INVITE_REQUIRED",
                message="Регистрация возможна только по инвайт-коду или приглашению.",
            )

        if alpha_code is not None:
            if not settings.alpha_invite_code or not constant_time_equals(
                alpha_code, settings.alpha_invite_code
            ):
                raise AppError(
                    status_code=403,
                    code="INVITE_INVALID",
                    message="Недействительный системный инвайт-код.",
                )

    if raw_invite_token is not None:
        token_hash = hash_invite_token(raw_invite_token)
        invite_row = (
            await session.execute(
                select(Invite).where(Invite.token_hash == token_hash).with_for_update()
            )
        ).scalar_one_or_none()

        if invite_row is None or invite_row.revoked_at is not None:
            raise AppError(
                status_code=403,
                code="INVITE_INVALID",
                message="Приглашение недействительно или отозвано.",
            )
        if invite_row.expires_at <= now or invite_row.used_count >= invite_row.max_uses:
            raise AppError(
                status_code=403,
                code="INVITE_EXPIRED",
                message="Срок действия приглашения истёк или лимит использований исчерпан.",
            )

        target_ws = await session.get(Workspace, invite_row.workspace_id)
        if target_ws is None or not target_ws.is_active:
            raise AppError(
                status_code=403,
                code="INVITE_INVALID",
                message="Целевое рабочее пространство недоступно.",
            )

    existing = (
        await session.execute(select(User.id).where(User.login == normalized_login))
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            status_code=409,
            code="CONFLICT",
            message="Пользователь с таким логином уже существует.",
        )

    user = User(
        login=normalized_login,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        is_superadmin=False,
        is_active=True,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(
            status_code=409,
            code="CONFLICT",
            message="Пользователь с таким логином уже существует.",
        ) from exc

    personal_ws = Workspace(
        name="Personal",
        type="personal",
        owner_user_id=user.id,
        is_active=True,
    )
    session.add(personal_ws)
    await session.flush()

    session.add(
        WorkspaceMember(
            workspace_id=personal_ws.id,
            user_id=user.id,
            role="admin",
        )
    )

    if invite_row is not None:
        invite_row.used_count += 1
        session.add(
            WorkspaceMember(
                workspace_id=invite_row.workspace_id,
                user_id=user.id,
                role=invite_row.role,
            )
        )

    raw_session_token = await _create_session_for_user(session, user=user, settings=settings)
    await session.commit()

    response = await build_auth_me_response(session, user=user, settings=settings)
    return response, raw_session_token


async def login_user(
    session: AsyncSession,
    *,
    payload: LoginRequest,
    settings: Settings,
) -> tuple[AuthMeResponse, str]:
    """Authenticate user with Argon2id and create an opaque server session."""
    normalized_login = payload.login.strip().lower()
    user = (
        await session.execute(select(User).where(User.login == normalized_login))
    ).scalar_one_or_none()

    if (
        user is None
        or not user.is_active
        or not verify_password(user.password_hash, payload.password)
    ):
        raise AppError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Неверный логин или пароль.",
        )

    raw_session_token = await _create_session_for_user(session, user=user, settings=settings)
    await session.commit()

    response = await build_auth_me_response(session, user=user, settings=settings)
    return response, raw_session_token


async def revoke_session(session: AsyncSession, *, user_session: UserSession) -> None:
    """Revoke an active session on logout."""
    user_session.revoked_at = datetime.now(UTC)
    await session.commit()
