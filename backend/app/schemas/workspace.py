"""Schemas for workspaces, members, invites, limits, usage dashboard, and models."""

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import RubStr, TariffStr, UtcDatetime


class WorkspaceCreateRequest(BaseModel):
    """Payload for POST /api/v1/workspaces."""

    name: str = Field(min_length=1, max_length=120)


class WorkspaceResponse(BaseModel):
    """Workspace detail response."""

    id: uuid.UUID
    name: str
    type: str
    role: str
    monthly_limit_rub: RubStr
    created_at: UtcDatetime


class WorkspaceListResponse(BaseModel):
    """List of workspaces for current user."""

    items: list[WorkspaceResponse]


class MemberResponse(BaseModel):
    """Workspace member detail."""

    user_id: uuid.UUID
    login: str
    display_name: str
    role: str
    user_limit_override_rub: RubStr | None
    joined_at: UtcDatetime


class MemberListResponse(BaseModel):
    """List of workspace members."""

    items: list[MemberResponse]


class MemberUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/workspaces/{workspace_id}/members/{user_id}."""

    role: Literal["admin", "member"] | None = None
    user_limit_override_rub: Decimal | None = Field(default=None, ge=Decimal("0"))


class InviteCreateRequest(BaseModel):
    """Payload for POST /api/v1/workspaces/{workspace_id}/invites."""

    role: Literal["admin", "member"] = "member"
    max_uses: int = Field(default=1, ge=1, le=1000)
    expires_in_hours: int = Field(default=72, ge=1, le=24 * 90)


class InviteCreateResponse(BaseModel):
    """Response for POST /api/v1/workspaces/{workspace_id}/invites (includes raw token once)."""

    id: uuid.UUID
    invite_token: str
    role: str
    max_uses: int
    used_count: int
    expires_at: UtcDatetime


class InviteItemResponse(BaseModel):
    """Invite entry in GET /api/v1/workspaces/{workspace_id}/invites (never exposes token)."""

    id: uuid.UUID
    role: str
    max_uses: int
    used_count: int
    expires_at: UtcDatetime
    revoked_at: UtcDatetime | None


class InviteListResponse(BaseModel):
    """List of workspace invites."""

    items: list[InviteItemResponse]


class WorkspaceLimitsUpdateRequest(BaseModel):
    """Payload for PATCH /api/v1/workspaces/{workspace_id}/limits."""

    monthly_limit_rub: Decimal = Field(ge=Decimal("0"))


class UsageQuotasResponse(BaseModel):
    """3-level quota snapshot for workspace usage dashboard."""

    user_daily_limit_rub: RubStr
    user_daily_spent_rub: RubStr
    user_daily_remaining_rub: RubStr
    workspace_monthly_limit_rub: RubStr
    workspace_monthly_spent_rub: RubStr
    workspace_monthly_remaining_rub: RubStr
    global_budget_cap_rub: RubStr
    global_spent_rub: RubStr
    global_remaining_rub: RubStr


class UsageByModelItem(BaseModel):
    """Aggregated usage row per model."""

    model_code: str
    display_name: str
    requests: int
    cost_rub: RubStr


class UsageByMemberItem(BaseModel):
    """Aggregated usage row per workspace member."""

    user_id: uuid.UUID
    display_name: str
    requests: int
    cost_rub: RubStr


class WorkspaceUsageResponse(BaseModel):
    """Response for GET /api/v1/workspaces/{workspace_id}/usage."""

    workspace_id: uuid.UUID
    provider_mode: str
    period: str
    quotas: UsageQuotasResponse
    by_model: list[UsageByModelItem]
    by_member: list[UsageByMemberItem]


class ModelItemResponse(BaseModel):
    """Public model registry entry returned by GET /api/v1/models."""

    id: uuid.UUID
    code: str
    display_name: str
    modality: str
    max_context_tokens: int
    input_price_per_1m_rub: TariffStr
    output_price_per_1m_rub: TariffStr
    unit_price_rub: RubStr


class ModelListResponse(BaseModel):
    """Response for GET /api/v1/models."""

    items: list[ModelItemResponse]
