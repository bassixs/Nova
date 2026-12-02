"""Schemas for authentication endpoints."""

import uuid

from pydantic import BaseModel, Field

from app.schemas.common import RubStr


class RegisterRequest(BaseModel):
    """Payload for POST /api/v1/auth/register."""

    login: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    alpha_invite_code: str | None = None
    invite_token: str | None = None


class LoginRequest(BaseModel):
    """Payload for POST /api/v1/auth/login."""

    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    """Authenticated user profile summary."""

    id: uuid.UUID
    login: str
    display_name: str
    is_superadmin: bool


class WorkspaceSummary(BaseModel):
    """Brief workspace entry embedded in /auth/me."""

    id: uuid.UUID
    name: str
    type: str
    role: str


class LimitsSummary(BaseModel):
    """Global and user quota summary embedded in /auth/me."""

    provider_mode: str
    user_daily_limit_rub: RubStr
    user_daily_spent_rub: RubStr
    global_budget_cap_rub: RubStr
    global_spent_rub: RubStr
    emergency_stop: bool


class AuthMeResponse(BaseModel):
    """Unified response for /auth/register, /auth/login, and /auth/me."""

    user: UserSummary
    workspaces: list[WorkspaceSummary]
    limits_summary: LimitsSummary
