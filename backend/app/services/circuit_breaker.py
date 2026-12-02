"""Three-level Circuit Breaker (user -> workspace -> global) and Usage Ledger protocol."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from typing import Literal

from sqlalchemy import case, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import (
    ModelRecord,
    SystemLimits,
    UsageLedger,
    User,
    Workspace,
    WorkspaceMember,
)
from app.schemas.auth import LimitsSummary
from app.schemas.common import RUB_QUANT, format_rub, quantize_rub
from app.schemas.workspace import (
    UsageByMemberItem,
    UsageByModelItem,
    UsageQuotasResponse,
    WorkspaceUsageResponse,
)

LOCK_NS_GLOBAL = 1
LOCK_NS_WORKSPACE = 2
LOCK_NS_USER = 3

ZERO_RUB = Decimal("0.0000")


def _utc_day_start(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def _utc_month_start(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _effective_cost_expr():
    return func.coalesce(
        func.sum(
            case(
                (UsageLedger.status == "settled", UsageLedger.actual_cost_rub),
                (
                    UsageLedger.status.in_(("reserved", "unknown_outcome")),
                    UsageLedger.reserved_cost_rub,
                ),
                else_=Decimal("0"),
            )
        ),
        Decimal("0"),
    )


def estimate_max_cost_rub(
    model: ModelRecord,
    *,
    estimated_prompt_tokens: int = 0,
    max_output_tokens: int | None = None,
    units: int = 1,
) -> Decimal:
    """Compute conservative upper-bound reservation cost rounded up to 0.0001 RUB."""
    if model.modality == "text":
        if estimated_prompt_tokens < 0:
            raise AppError(
                status_code=400,
                code="VALIDATION_ERROR",
                message="Количество входных токенов не может быть отрицательным.",
            )
        if max_output_tokens is None or max_output_tokens <= 0:
            raise AppError(
                status_code=400,
                code="VALIDATION_ERROR",
                message="Для текстовой модели требуется положительный max_output_tokens.",
            )
        raw_cost = (
            Decimal(estimated_prompt_tokens) * model.input_price_per_1m_rub
            + Decimal(max_output_tokens) * model.output_price_per_1m_rub
        ) / Decimal("1000000")
        return raw_cost.quantize(RUB_QUANT, rounding=ROUND_CEILING)

    if units < 1:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Количество единиц генерации должно быть >= 1.",
        )
    raw_cost = Decimal(units) * model.unit_price_rub
    return raw_cost.quantize(RUB_QUANT, rounding=ROUND_CEILING)


def calculate_actual_cost_rub(
    model: ModelRecord,
    *,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    units: int = 0,
) -> Decimal:
    """Compute final RUB cost using Model Registry pricing without float arithmetic."""
    if model.modality == "text":
        raw_cost = (
            Decimal(prompt_tokens) * model.input_price_per_1m_rub
            + Decimal(completion_tokens) * model.output_price_per_1m_rub
        ) / Decimal("1000000")
        return quantize_rub(raw_cost)
    raw_cost = Decimal(units) * model.unit_price_rub
    return quantize_rub(raw_cost)


async def sweep_stale_reservations(
    session: AsyncSession,
    *,
    provider_mode: str,
    now: datetime,
    stale_minutes: int = 10,
) -> int:
    """Move expired reserved entries to unknown_outcome while keeping reserved_cost_rub held."""
    cutoff = now - timedelta(minutes=stale_minutes)
    stmt = (
        update(UsageLedger)
        .where(
            UsageLedger.provider_mode == provider_mode,
            UsageLedger.status == "reserved",
            UsageLedger.settled_at.is_(None),
            or_(
                UsageLedger.expires_at < now,
                (UsageLedger.expires_at.is_(None) & (UsageLedger.created_at < cutoff)),
            ),
        )
        .values(
            status="unknown_outcome",
            reconciliation_note=func.coalesce(
                UsageLedger.reconciliation_note, "reservation_ttl_expired"
            ),
        )
    )
    result = await session.execute(stmt)
    return int(result.rowcount or 0)


async def _acquire_advisory_locks(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Acquire PostgreSQL advisory locks in strict order: global -> workspace -> user."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, :key)"),
        {"ns": LOCK_NS_GLOBAL, "key": 1},
    )
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, hashtext(CAST(:uid AS text)))"),
        {"ns": LOCK_NS_WORKSPACE, "uid": str(workspace_id)},
    )
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, hashtext(CAST(:uid AS text)))"),
        {"ns": LOCK_NS_USER, "uid": str(user_id)},
    )


async def _get_system_limits(session: AsyncSession) -> SystemLimits:
    limits = await session.get(SystemLimits, 1)
    if limits is None:
        raise AppError(
            status_code=503,
            code="EMERGENCY_STOP_ACTIVE",
            message="Конфигурация лимитов платформы не инициализирована.",
        )
    return limits


async def _compute_spent_rub(
    session: AsyncSession,
    *,
    provider_mode: str,
    now: datetime,
    user_id: uuid.UUID | None = None,
    workspace_id: uuid.UUID | None = None,
) -> tuple[Decimal, Decimal, Decimal]:
    """Compute (user_daily_spent, workspace_monthly_spent, global_spent) for provider_mode."""
    day_start = _utc_day_start(now)
    month_start = _utc_month_start(now)

    user_daily_spent = ZERO_RUB
    if user_id is not None:
        user_daily_spent = quantize_rub(
            Decimal(
                (
                    await session.execute(
                        select(_effective_cost_expr()).where(
                            UsageLedger.provider_mode == provider_mode,
                            UsageLedger.user_id == user_id,
                            UsageLedger.created_at >= day_start,
                        )
                    )
                ).scalar_one()
            )
        )

    workspace_monthly_spent = ZERO_RUB
    if workspace_id is not None:
        workspace_monthly_spent = quantize_rub(
            Decimal(
                (
                    await session.execute(
                        select(_effective_cost_expr()).where(
                            UsageLedger.provider_mode == provider_mode,
                            UsageLedger.workspace_id == workspace_id,
                            UsageLedger.created_at >= month_start,
                        )
                    )
                ).scalar_one()
            )
        )

    global_spent = quantize_rub(
        Decimal(
            (
                await session.execute(
                    select(_effective_cost_expr()).where(
                        UsageLedger.provider_mode == provider_mode,
                    )
                )
            ).scalar_one()
        )
    )

    return user_daily_spent, workspace_monthly_spent, global_spent


async def reserve(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    model_id: uuid.UUID,
    operation_type: Literal["chat", "scenario", "image", "video"],
    provider_mode: Literal["live", "mock"],
    estimated_cost_rub: Decimal | None = None,
    estimated_prompt_tokens: int = 0,
    max_output_tokens: int | None = None,
    units: int = 1,
    idempotency_key: str | None = None,
    reference_id: uuid.UUID | None = None,
    stale_minutes: int = 10,
    now: datetime | None = None,
    auto_commit: bool = True,
) -> UsageLedger:
    """Phase 1 (Reserve): lock global->workspace->user, validate idempotency & quotas."""
    normalized_key: str | None = None
    if idempotency_key is not None:
        normalized_key = idempotency_key.strip()
        if not normalized_key or len(normalized_key) > 128:
            raise AppError(
                status_code=400,
                code="VALIDATION_ERROR",
                message="Idempotency-Key должен содержать от 1 до 128 символов.",
            )

    if max_output_tokens is not None and max_output_tokens <= 0:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            message="max_output_tokens должен быть положительным целым числом.",
        )

    if estimated_cost_rub is not None and estimated_cost_rub < Decimal("0"):
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Оценочная стоимость не может быть отрицательной.",
        )

    current_time = now or datetime.now(UTC)

    try:
        await _acquire_advisory_locks(session, workspace_id=workspace_id, user_id=user_id)

        limits = await _get_system_limits(session)
        if limits.emergency_stop:
            raise AppError(
                status_code=503,
                code="EMERGENCY_STOP_ACTIVE",
                message="Аварийная остановка платных вызовов активирована.",
            )

        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or not workspace.is_active:
            raise AppError(
                status_code=403,
                code="FORBIDDEN_WORKSPACE",
                message="Доступ к рабочему пространству запрещён.",
            )

        member = (
            await session.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise AppError(
                status_code=403,
                code="FORBIDDEN_WORKSPACE",
                message="Пользователь не состоит в данном рабочем пространстве.",
            )

        user = await session.get(User, user_id)
        if user is None or not user.is_active:
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="Учётная запись неактивна или не найдена.",
            )

        model = await session.get(ModelRecord, model_id)
        if model is None or not model.is_enabled:
            raise AppError(
                status_code=403,
                code="FEATURE_DISABLED",
                message="Выбранная модель отключена или недоступна.",
            )
        is_video_or_stretch = model.modality == "video" or model.is_stretch_goal
        if is_video_or_stretch and not limits.video_feature_enabled:
            raise AppError(
                status_code=403,
                code="FEATURE_DISABLED",
                message="Видеогенерация (Stretch Goal) заблокирована.",
            )

        est = (
            quantize_rub(estimated_cost_rub)
            if estimated_cost_rub is not None
            else estimate_max_cost_rub(
                model,
                estimated_prompt_tokens=estimated_prompt_tokens,
                max_output_tokens=max_output_tokens,
                units=units,
            )
        )

        if normalized_key is not None:
            existing = (
                await session.execute(
                    select(UsageLedger)
                    .where(
                        UsageLedger.workspace_id == workspace_id,
                        UsageLedger.user_id == user_id,
                        UsageLedger.idempotency_key == normalized_key,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if existing is not None:
                same_params = (
                    existing.model_id == model_id
                    and existing.operation_type == operation_type
                    and existing.max_output_tokens == max_output_tokens
                    and existing.reserved_cost_rub == est
                    and existing.provider_mode == provider_mode
                )
                if not same_params:
                    raise AppError(
                        status_code=409,
                        code="IDEMPOTENCY_CONFLICT",
                        message="Ключ идемпотентности уже использован с другими параметрами.",
                        details={"idempotency_key": normalized_key},
                    )
                if auto_commit:
                    await session.commit()
                return existing

        await sweep_stale_reservations(
            session,
            provider_mode=provider_mode,
            now=current_time,
            stale_minutes=stale_minutes,
        )

        user_limit = quantize_rub(
            member.user_limit_override_rub
            if member.user_limit_override_rub is not None
            else (
                user.daily_limit_rub
                if user.daily_limit_rub is not None
                else limits.default_user_daily_limit_rub
            )
        )
        workspace_limit = quantize_rub(
            workspace.monthly_limit_rub
            if workspace.monthly_limit_rub is not None
            else limits.default_workspace_monthly_limit_rub
        )
        global_limit = quantize_rub(limits.global_budget_cap_rub)

        user_spent, workspace_spent, global_spent = await _compute_spent_rub(
            session,
            provider_mode=provider_mode,
            now=current_time,
            user_id=user_id,
            workspace_id=workspace_id,
        )

        if user_spent + est > user_limit:
            raise AppError(
                status_code=429,
                code="LIMIT_EXCEEDED_USER",
                message="Дневной лимит пользователя исчерпан.",
                details={
                    "level": "user",
                    "limit_rub": format_rub(user_limit),
                    "spent_rub": format_rub(user_spent),
                    "estimated_rub": format_rub(est),
                },
            )

        if workspace_spent + est > workspace_limit:
            raise AppError(
                status_code=429,
                code="LIMIT_EXCEEDED_WORKSPACE",
                message="Месячный лимит рабочего пространства исчерпан.",
                details={
                    "level": "workspace",
                    "limit_rub": format_rub(workspace_limit),
                    "spent_rub": format_rub(workspace_spent),
                    "estimated_rub": format_rub(est),
                },
            )

        if global_spent + est > global_limit:
            raise AppError(
                status_code=429,
                code="LIMIT_EXCEEDED_GLOBAL",
                message="Достигнут глобальный потолок расходов платформы.",
                details={
                    "level": "global",
                    "limit_rub": format_rub(global_limit),
                    "spent_rub": format_rub(global_spent),
                    "estimated_rub": format_rub(est),
                },
            )

        ledger = UsageLedger(
            workspace_id=workspace_id,
            user_id=user_id,
            model_id=model_id,
            operation_type=operation_type,
            reference_id=reference_id,
            idempotency_key=normalized_key,
            provider_mode=provider_mode,
            status="reserved",
            max_output_tokens=max_output_tokens,
            prompt_tokens=0,
            completion_tokens=0,
            units=0,
            reserved_cost_rub=est,
            actual_cost_rub=ZERO_RUB,
            overage_rub=ZERO_RUB,
            expires_at=current_time + timedelta(minutes=stale_minutes),
            created_at=current_time,
        )
        session.add(ledger)
        await session.flush()
        if auto_commit:
            await session.commit()
        return ledger
    except Exception:
        if auto_commit:
            await session.rollback()
        raise


async def mark_unknown_outcome(
    session: AsyncSession,
    ledger_id: uuid.UUID,
    *,
    reason: str = "provider_timeout_or_network_error",
    auto_commit: bool = True,
) -> UsageLedger:
    """Move reserved entry to unknown_outcome on timeout/network failure, keeping hold."""
    try:
        ledger = (
            await session.execute(
                select(UsageLedger).where(UsageLedger.id == ledger_id).with_for_update()
            )
        ).scalar_one_or_none()
        if ledger is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Запись биллинга не найдена.")
        if ledger.status == "unknown_outcome":
            if not ledger.reconciliation_note and reason:
                ledger.reconciliation_note = reason
            await session.flush()
            if auto_commit:
                await session.commit()
            return ledger
        if ledger.status != "reserved":
            raise AppError(
                status_code=409,
                code="CONFLICT",
                message=f"Нельзя перевести в unknown_outcome запись со статусом '{ledger.status}'.",
            )

        ledger.status = "unknown_outcome"
        ledger.reconciliation_note = reason
        await session.flush()
        if auto_commit:
            await session.commit()
        return ledger
    except Exception:
        if auto_commit:
            await session.rollback()
        raise


async def settle(
    session: AsyncSession,
    ledger_id: uuid.UUID,
    *,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    units: int = 0,
    actual_cost_rub: Decimal | None = None,
    reference_id: uuid.UUID | None = None,
    reconciliation_note: str | None = None,
    now: datetime | None = None,
    auto_commit: bool = True,
) -> UsageLedger:
    """Phase 2a (Settle): finalize reserved or unknown_outcome entry and compute overage."""
    current_time = now or datetime.now(UTC)
    try:
        ledger = (
            await session.execute(
                select(UsageLedger).where(UsageLedger.id == ledger_id).with_for_update()
            )
        ).scalar_one_or_none()
        if ledger is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Запись биллинга не найдена.")
        if ledger.status not in ("reserved", "unknown_outcome"):
            raise AppError(
                status_code=409,
                code="CONFLICT",
                message=f"Нельзя закрыть запись со статусом '{ledger.status}'.",
            )

        if actual_cost_rub is None:
            model = await session.get(ModelRecord, ledger.model_id)
            if model is None:
                raise AppError(status_code=404, code="NOT_FOUND", message="Модель не найдена.")
            final_cost = calculate_actual_cost_rub(
                model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                units=units,
            )
        else:
            if actual_cost_rub < Decimal("0"):
                raise AppError(
                    status_code=400,
                    code="VALIDATION_ERROR",
                    message="Итоговая стоимость не может быть отрицательной.",
                )
            final_cost = quantize_rub(actual_cost_rub)

        overage = max(ZERO_RUB, quantize_rub(final_cost - ledger.reserved_cost_rub))

        ledger.status = "settled"
        ledger.prompt_tokens = prompt_tokens
        ledger.completion_tokens = completion_tokens
        ledger.units = units
        ledger.actual_cost_rub = final_cost
        ledger.overage_rub = overage
        ledger.settled_at = current_time
        if reference_id is not None:
            ledger.reference_id = reference_id
        if reconciliation_note is not None:
            ledger.reconciliation_note = reconciliation_note

        await session.flush()

        if ledger.provider_mode == "live":
            await session.execute(
                text("SELECT pg_advisory_xact_lock(:ns, :key)"),
                {"ns": LOCK_NS_GLOBAL, "key": 1},
            )
            limits = (
                await session.execute(
                    select(SystemLimits).where(SystemLimits.id == 1).with_for_update()
                )
            ).scalar_one_or_none()
            if limits is not None:
                _, _, live_global_spent = await _compute_spent_rub(
                    session,
                    provider_mode="live",
                    now=current_time,
                )
                if live_global_spent >= quantize_rub(limits.global_budget_cap_rub):
                    limits.emergency_stop = True

        await session.flush()
        if auto_commit:
            await session.commit()
        return ledger
    except Exception:
        if auto_commit:
            await session.rollback()
        raise


async def release(
    session: AsyncSession,
    ledger_id: uuid.UUID,
    *,
    reason: str | None = None,
    now: datetime | None = None,
    auto_commit: bool = True,
) -> UsageLedger:
    """Phase 2b (Release): release reserved budget on confirmed pre-generation refusal."""
    current_time = now or datetime.now(UTC)
    try:
        ledger = (
            await session.execute(
                select(UsageLedger).where(UsageLedger.id == ledger_id).with_for_update()
            )
        ).scalar_one_or_none()
        if ledger is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Запись биллинга не найдена.")
        if ledger.status != "reserved":
            raise AppError(
                status_code=409,
                code="CONFLICT",
                message=f"Нельзя освободить запись со статусом '{ledger.status}'.",
            )

        ledger.status = "released"
        ledger.actual_cost_rub = ZERO_RUB
        ledger.overage_rub = ZERO_RUB
        ledger.settled_at = current_time
        if reason is not None:
            ledger.reconciliation_note = reason

        await session.flush()
        if auto_commit:
            await session.commit()
        return ledger
    except Exception:
        if auto_commit:
            await session.rollback()
        raise


async def reconcile_release(
    session: AsyncSession,
    ledger_id: uuid.UUID,
    *,
    reconciliation_note: str,
    now: datetime | None = None,
    auto_commit: bool = True,
) -> UsageLedger:
    """Explicitly release an unknown_outcome entry after verified provider reconciliation."""
    note = reconciliation_note.strip()
    if not note:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Для сверки требуется непустой комментарий reconciliation_note.",
        )

    current_time = now or datetime.now(UTC)
    try:
        ledger = (
            await session.execute(
                select(UsageLedger).where(UsageLedger.id == ledger_id).with_for_update()
            )
        ).scalar_one_or_none()
        if ledger is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Запись биллинга не найдена.")
        if ledger.status != "unknown_outcome":
            raise AppError(
                status_code=409,
                code="CONFLICT",
                message=f"Сверка отмены возможна только из unknown_outcome, не '{ledger.status}'.",
            )

        ledger.status = "released"
        ledger.actual_cost_rub = ZERO_RUB
        ledger.overage_rub = ZERO_RUB
        ledger.reconciliation_note = note
        ledger.settled_at = current_time

        await session.flush()
        if auto_commit:
            await session.commit()
        return ledger
    except Exception:
        if auto_commit:
            await session.rollback()
        raise


async def get_user_limits_summary(
    session: AsyncSession,
    *,
    user: User,
    provider_mode: str,
    stale_minutes: int = 10,
) -> LimitsSummary:
    """Return user and global spending summary for GET /api/v1/auth/me."""
    now = datetime.now(UTC)
    await sweep_stale_reservations(
        session,
        provider_mode=provider_mode,
        now=now,
        stale_minutes=stale_minutes,
    )
    limits = await _get_system_limits(session)
    user_limit = quantize_rub(
        user.daily_limit_rub
        if user.daily_limit_rub is not None
        else limits.default_user_daily_limit_rub
    )
    user_spent, _, global_spent = await _compute_spent_rub(
        session,
        provider_mode=provider_mode,
        now=now,
        user_id=user.id,
        workspace_id=None,
    )
    return LimitsSummary(
        provider_mode=provider_mode,
        user_daily_limit_rub=user_limit,
        user_daily_spent_rub=user_spent,
        global_budget_cap_rub=quantize_rub(limits.global_budget_cap_rub),
        global_spent_rub=global_spent,
        emergency_stop=limits.emergency_stop,
    )


async def get_workspace_usage_dashboard(
    session: AsyncSession,
    *,
    workspace: Workspace,
    member: WorkspaceMember,
    user: User,
    provider_mode: str,
    period: str = "current_month",
    stale_minutes: int = 10,
) -> WorkspaceUsageResponse:
    """Return workspace usage dashboard matching GET /api/v1/workspaces/{id}/usage."""
    now = datetime.now(UTC)
    await sweep_stale_reservations(
        session,
        provider_mode=provider_mode,
        now=now,
        stale_minutes=stale_minutes,
    )
    limits = await _get_system_limits(session)

    user_limit = quantize_rub(
        member.user_limit_override_rub
        if member.user_limit_override_rub is not None
        else (
            user.daily_limit_rub
            if user.daily_limit_rub is not None
            else limits.default_user_daily_limit_rub
        )
    )
    workspace_limit = quantize_rub(
        workspace.monthly_limit_rub
        if workspace.monthly_limit_rub is not None
        else limits.default_workspace_monthly_limit_rub
    )
    global_limit = quantize_rub(limits.global_budget_cap_rub)

    user_spent, workspace_spent, global_spent = await _compute_spent_rub(
        session,
        provider_mode=provider_mode,
        now=now,
        user_id=user.id,
        workspace_id=workspace.id,
    )

    month_start = _utc_month_start(now)

    model_cost_sum = func.coalesce(func.sum(UsageLedger.actual_cost_rub), Decimal("0"))
    model_rows = (
        await session.execute(
            select(
                ModelRecord.code,
                ModelRecord.display_name,
                func.count(UsageLedger.id).label("requests"),
                model_cost_sum.label("cost_rub"),
            )
            .join(ModelRecord, ModelRecord.id == UsageLedger.model_id)
            .where(
                UsageLedger.workspace_id == workspace.id,
                UsageLedger.provider_mode == provider_mode,
                UsageLedger.status == "settled",
                UsageLedger.created_at >= month_start,
            )
            .group_by(ModelRecord.code, ModelRecord.display_name)
            .order_by(model_cost_sum.desc())
        )
    ).all()

    member_cost_sum = func.coalesce(func.sum(UsageLedger.actual_cost_rub), Decimal("0"))
    member_rows = (
        await session.execute(
            select(
                User.id,
                User.display_name,
                func.count(UsageLedger.id).label("requests"),
                member_cost_sum.label("cost_rub"),
            )
            .join(User, User.id == UsageLedger.user_id)
            .where(
                UsageLedger.workspace_id == workspace.id,
                UsageLedger.provider_mode == provider_mode,
                UsageLedger.status == "settled",
                UsageLedger.created_at >= month_start,
            )
            .group_by(User.id, User.display_name)
            .order_by(member_cost_sum.desc())
        )
    ).all()

    return WorkspaceUsageResponse(
        workspace_id=workspace.id,
        provider_mode=provider_mode,
        period=period,
        quotas=UsageQuotasResponse(
            user_daily_limit_rub=user_limit,
            user_daily_spent_rub=user_spent,
            user_daily_remaining_rub=max(ZERO_RUB, quantize_rub(user_limit - user_spent)),
            workspace_monthly_limit_rub=workspace_limit,
            workspace_monthly_spent_rub=workspace_spent,
            workspace_monthly_remaining_rub=max(
                ZERO_RUB, quantize_rub(workspace_limit - workspace_spent)
            ),
            global_budget_cap_rub=global_limit,
            global_spent_rub=global_spent,
            global_remaining_rub=max(ZERO_RUB, quantize_rub(global_limit - global_spent)),
        ),
        by_model=[
            UsageByModelItem(
                model_code=row.code,
                display_name=row.display_name,
                requests=int(row.requests),
                cost_rub=quantize_rub(Decimal(row.cost_rub)),
            )
            for row in model_rows
        ],
        by_member=[
            UsageByMemberItem(
                user_id=row.id,
                display_name=row.display_name,
                requests=int(row.requests),
                cost_rub=quantize_rub(Decimal(row.cost_rub)),
            )
            for row in member_rows
        ],
    )
