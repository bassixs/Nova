"""Authentication endpoints (/api/v1/auth/*)."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, get_auth_context, get_current_user
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import AuthMeResponse, LoginRequest, RegisterRequest
from app.services.auth import (
    build_auth_me_response,
    login_user,
    register_user,
    revoke_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


@router.post("/register", response_model=AuthMeResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    """Register a new user in invite_only mode and set session cookie."""
    auth_me, raw_token = await register_user(db, payload=payload, settings=settings)
    _set_session_cookie(response, raw_token, settings)
    return auth_me


@router.post("/login", response_model=AuthMeResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    """Authenticate user and issue HttpOnly session cookie."""
    auth_me, raw_token = await login_user(db, payload=payload, settings=settings)
    _set_session_cookie(response, raw_token, settings)
    return auth_me


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Revoke current session and clear cookie."""
    await revoke_session(db, user_session=auth.session)
    response.status_code = status.HTTP_204_NO_CONTENT
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return response


@router.get("/me", response_model=AuthMeResponse)
async def get_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    """Return authenticated user profile, workspaces, and limits summary."""
    return await build_auth_me_response(db, user=user, settings=settings)
