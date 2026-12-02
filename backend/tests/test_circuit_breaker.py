"""Tests for 3-level Circuit Breaker, BUG-001..004 regressions, and mock/live isolation."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import hash_password
from app.db.models import (
    Chat,
    ModelRecord,
    SystemLimits,
    UsageLedger,
    User,
    Workspace,
    WorkspaceMember,
)
from app.services import circuit_breaker


async def _get_admin_context(db: AsyncSession, login: str):
    user = (await db.execute(select(User).where(User.login == login.lower()))).scalar_one()
    ws = (
        await db.execute(
            select(Workspace).where(
                Workspace.owner_user_id == user.id,
                Workspace.type == "personal",
            )
        )
    ).scalar_one()
    text_model = (
        await db.execute(select(ModelRecord).where(ModelRecord.code == "gpt-4o-mini"))
    ).scalar_one()
    image_model = (
        await db.execute(select(ModelRecord).where(ModelRecord.code == "flux-schnell"))
    ).scalar_one()
    video_model = (
        await db.execute(select(ModelRecord).where(ModelRecord.code == "kling-v1-standard"))
    ).scalar_one()
    return user, ws, text_model, image_model, video_model


async def test_reserve_settle_release_and_stale_sweep(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, video_model = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id = user.id, ws.id
    text_model_id, video_model_id = text_model.id, video_model.id

    # Disabled / Stretch Goal video model must be rejected with 403 FEATURE_DISABLED
    with pytest.raises(AppError) as exc_video:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=video_model_id,
            operation_type="video",
            estimated_cost_rub=Decimal("35.0000"),
            provider_mode="mock",
        )
    assert exc_video.value.status_code == 403
    assert exc_video.value.code == "FEATURE_DISABLED"

    # Reserve -> Settle computes exact cost from Model Registry
    res1 = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("5.0000"),
        provider_mode="mock",
    )
    assert res1.can_execute is True
    assert res1.is_replayed is False
    ledger1 = res1.ledger
    assert ledger1.status == "reserved"

    # 1000 input @ 15/1M + 500 output @ 60/1M = 0.015 + 0.030 = 0.0450 RUB
    settled = await circuit_breaker.settle(
        db_session,
        ledger1.id,
        prompt_tokens=1000,
        completion_tokens=500,
    )
    assert settled.status == "settled"
    assert settled.actual_cost_rub == Decimal("0.0450")
    assert settled.settled_at is not None

    # Reserve -> Release sets actual_cost_rub = 0 and frees quota
    res2 = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("10.0000"),
        provider_mode="mock",
    )
    released = await circuit_breaker.release(db_session, res2.ledger.id)
    assert released.status == "released"
    assert released.actual_cost_rub == Decimal("0.0000")

    # Stale reservation (>10 minutes) moves to unknown_outcome and keeps holding quota
    stale_time = datetime.now(UTC) - timedelta(minutes=15)
    stale_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("99.0000"),
        provider_mode="mock",
        now=stale_time,
    )
    stale_id = stale_res.ledger.id
    swept = await circuit_breaker.sweep_stale_reservations(
        db_session,
        provider_mode="mock",
    )
    assert swept == 1

    refreshed_stale = await db_session.get(UsageLedger, stale_id, populate_existing=True)
    assert refreshed_stale is not None
    assert refreshed_stale.status == "unknown_outcome"
    assert refreshed_stale.settled_at is None
    assert refreshed_stale.reconciliation_note == "reservation_ttl_expired"

    # Held 99.0000 in unknown_outcome still blocks another 99.0000 reserve
    with pytest.raises(AppError) as exc_held:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            estimated_cost_rub=Decimal("99.0000"),
            provider_mode="mock",
        )
    assert exc_held.value.status_code == 429
    assert exc_held.value.code == "LIMIT_EXCEEDED_USER"

    # Explicit verified reconciliation releases the hold so quota becomes available again
    reconciled = await circuit_breaker.reconcile_release(
        db_session,
        stale_id,
        reconciliation_note="verified_zero_usage_on_provider",
    )
    assert reconciled.status == "released"
    assert reconciled.actual_cost_rub == Decimal("0.0000")

    fresh_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("99.0000"),
        provider_mode="mock",
    )
    assert fresh_res.can_execute is True
    assert fresh_res.ledger.status == "reserved"


async def test_three_level_limits_override_and_emergency_stop(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id, text_model_id = user.id, ws.id, text_model.id

    # Level 1: User daily limit (default 100.0000)
    with pytest.raises(AppError) as exc_user:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            estimated_cost_rub=Decimal("101.0000"),
            provider_mode="mock",
        )
    assert exc_user.value.status_code == 429
    assert exc_user.value.code == "LIMIT_EXCEEDED_USER"

    # Member override takes precedence over user/default daily limit
    member = (
        await db_session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).scalar_one()
    member.user_limit_override_rub = Decimal("20.0000")
    await db_session.commit()

    with pytest.raises(AppError) as exc_override:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            estimated_cost_rub=Decimal("25.0000"),
            provider_mode="mock",
        )
    assert exc_override.value.status_code == 429
    assert exc_override.value.code == "LIMIT_EXCEEDED_USER"
    assert exc_override.value.details["limit_rub"] == "20.0000"

    # Level 2: Workspace monthly limit (raise user limit above workspace limit)
    member = (
        await db_session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).scalar_one()
    ws = await db_session.get(Workspace, ws_id)
    assert ws is not None
    member.user_limit_override_rub = Decimal("600.0000")
    ws.monthly_limit_rub = Decimal("150.0000")
    await db_session.commit()

    with pytest.raises(AppError) as exc_ws:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            estimated_cost_rub=Decimal("160.0000"),
            provider_mode="mock",
        )
    assert exc_ws.value.status_code == 429
    assert exc_ws.value.code == "LIMIT_EXCEEDED_WORKSPACE"

    # Level 3: Global cap (2500.0000) across multiple workspaces/users
    member = (
        await db_session.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).scalar_one()
    ws = await db_session.get(Workspace, ws_id)
    assert ws is not None
    ws.monthly_limit_rub = Decimal("2500.0000")
    member.user_limit_override_rub = Decimal("2500.0000")
    await db_session.commit()

    other_user = User(
        login="other_spender",
        display_name="Other Spender",
        password_hash=hash_password("StrongPassword123!"),
        daily_limit_rub=Decimal("2500.0000"),
    )
    db_session.add(other_user)
    await db_session.flush()
    other_ws = Workspace(
        name="Other WS",
        type="personal",
        owner_user_id=other_user.id,
        monthly_limit_rub=Decimal("2500.0000"),
    )
    db_session.add(other_ws)
    await db_session.flush()
    db_session.add(
        WorkspaceMember(workspace_id=other_ws.id, user_id=other_user.id, role="admin")
    )
    db_session.add(
        UsageLedger(
            workspace_id=other_ws.id,
            user_id=other_user.id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            status="settled",
            reserved_cost_rub=Decimal("2490.0000"),
            actual_cost_rub=Decimal("2490.0000"),
            settled_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    with pytest.raises(AppError) as exc_global:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            estimated_cost_rub=Decimal("15.0000"),
            provider_mode="mock",
        )
    assert exc_global.value.status_code == 429
    assert exc_global.value.code == "LIMIT_EXCEEDED_GLOBAL"
    assert exc_global.value.details["limit_rub"] == "2500.0000"

    # Emergency stop -> 503 EMERGENCY_STOP_ACTIVE
    limits = await db_session.get(SystemLimits, 1)
    assert limits is not None
    limits.emergency_stop = True
    await db_session.commit()

    with pytest.raises(AppError) as exc_stop:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            estimated_cost_rub=Decimal("1.0000"),
            provider_mode="mock",
        )
    assert exc_stop.value.status_code == 503
    assert exc_stop.value.code == "EMERGENCY_STOP_ACTIVE"


async def test_mock_and_live_modes_are_strictly_isolated(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )

    db_session.add(
        UsageLedger(
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="live",
            status="settled",
            reserved_cost_rub=Decimal("2500.0000"),
            actual_cost_rub=Decimal("2500.0000"),
            settled_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    mock_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        estimated_cost_rub=Decimal("50.0000"),
        provider_mode="mock",
    )
    assert mock_res.can_execute is True
    assert mock_res.ledger.status == "reserved"
    assert mock_res.ledger.provider_mode == "mock"

    with pytest.raises(AppError) as exc_live:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            estimated_cost_rub=Decimal("1.0000"),
            provider_mode="live",
        )
    assert exc_live.value.status_code == 429


async def test_concurrent_reservations_prevent_race_conditions(
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user.daily_limit_rub = Decimal("10.0000")
    ws.monthly_limit_rub = Decimal("500.0000")
    await db_session.commit()

    async def attempt_reserve() -> str:
        try:
            res = await circuit_breaker.reserve(
                session_factory,
                workspace_id=ws.id,
                user_id=user.id,
                model_id=text_model.id,
                operation_type="chat",
                estimated_cost_rub=Decimal("3.0000"),
                provider_mode="mock",
            )
            assert res.can_execute is True
            return "ok"
        except AppError as exc:
            if exc.code == "LIMIT_EXCEEDED_USER":
                return "429"
            raise

    results = await asyncio.gather(*(attempt_reserve() for _ in range(10)))
    assert results.count("ok") == 3
    assert results.count("429") == 7

    rows = (
        await db_session.execute(
            select(UsageLedger).where(
                UsageLedger.user_id == user.id,
                UsageLedger.provider_mode == "mock",
                UsageLedger.status == "reserved",
            )
        )
    ).scalars().all()
    total_reserved = sum((r.reserved_cost_rub for r in rows), Decimal("0"))
    assert len(rows) == 3
    assert total_reserved == Decimal("9.0000")


async def test_usage_dashboard_endpoint_aggregates_current_mode(
    client: AsyncClient,
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "login": test_settings.seed_admin_login,
            "password": test_settings.seed_admin_password,
        },
    )
    assert login_resp.status_code == 200
    user, ws, text_model, image_model, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )

    l1 = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            estimated_cost_rub=Decimal("5.0000"),
            provider_mode="mock",
        )
    ).ledger
    await circuit_breaker.settle(
        db_session, l1.id, prompt_tokens=100000, completion_tokens=50000
    )

    l2 = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=image_model.id,
            operation_type="image",
            estimated_cost_rub=Decimal("1.5000"),
            provider_mode="mock",
        )
    ).ledger
    await circuit_breaker.settle(db_session, l2.id, units=1)

    db_session.add(
        UsageLedger(
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="live",
            status="settled",
            reserved_cost_rub=Decimal("100.0000"),
            actual_cost_rub=Decimal("100.0000"),
            settled_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    resp = await client.get(f"/api/v1/workspaces/{ws.id}/usage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["workspace_id"] == str(ws.id)
    assert body["provider_mode"] == "mock"
    assert body["period"] == "current_month"

    quotas = body["quotas"]
    assert quotas["user_daily_limit_rub"] == "100.0000"
    assert quotas["user_daily_spent_rub"] == "6.0000"
    assert quotas["user_daily_remaining_rub"] == "94.0000"
    assert quotas["workspace_monthly_limit_rub"] == "500.0000"
    assert quotas["workspace_monthly_spent_rub"] == "6.0000"
    assert quotas["workspace_monthly_remaining_rub"] == "494.0000"
    assert quotas["global_budget_cap_rub"] == "2500.0000"
    assert quotas["global_spent_rub"] == "6.0000"
    assert quotas["global_remaining_rub"] == "2494.0000"

    assert len(body["by_model"]) == 2
    assert body["by_model"][0]["model_code"] == "gpt-4o-mini"
    assert body["by_model"][0]["cost_rub"] == "4.5000"
    assert body["by_model"][1]["model_code"] == "flux-schnell"
    assert body["by_model"][1]["cost_rub"] == "1.5000"

    assert len(body["by_member"]) == 1
    assert body["by_member"][0]["requests"] == 2
    assert body["by_member"][0]["cost_rub"] == "6.0000"


async def test_conservative_estimate_max_cost_rub_and_reserve_expires_at(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, image_model, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id = user.id, ws.id
    text_model_id, image_model_id = text_model.id, image_model.id

    expected_text = circuit_breaker.estimate_max_cost_rub(
        text_model,
        estimated_prompt_tokens=2000,
        max_output_tokens=4000,
    )
    assert expected_text == Decimal("0.2700")

    ceil_cost = circuit_breaker.estimate_max_cost_rub(
        text_model,
        estimated_prompt_tokens=1,
        max_output_tokens=1,
    )
    assert ceil_cost == Decimal("0.0001")

    expected_image = circuit_breaker.estimate_max_cost_rub(image_model, units=2)
    assert expected_image == Decimal("3.0000")

    now = datetime.now(UTC)
    text_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=2000,
        max_output_tokens=4000,
        stale_minutes=10,
        now=now,
    )
    assert text_res.can_execute is True
    assert text_res.ledger.reserved_cost_rub == Decimal("0.2700")
    assert text_res.ledger.max_output_tokens == 4000
    assert text_res.ledger.expires_at == now + timedelta(minutes=10)

    img_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=image_model_id,
        operation_type="image",
        provider_mode="mock",
        units=2,
        now=now,
    )
    assert img_res.ledger.reserved_cost_rub == Decimal("3.0000")


async def test_bug001_idempotency_prevents_double_provider_execution(
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """BUG-001 regression: single execution right, in-flight/unknown 409, collision 409."""
    user, ws, text_model, image_model, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id = user.id, ws.id
    text_model_id, image_model_id = text_model.id, image_model.id

    # 1) Concurrent 10-way race with identical idempotency_key: only 1 gets execution right
    async def race_call() -> str:
        try:
            res = await circuit_breaker.reserve(
                session_factory,
                workspace_id=ws_id,
                user_id=user_id,
                model_id=text_model_id,
                operation_type="chat",
                provider_mode="mock",
                estimated_prompt_tokens=10,
                max_output_tokens=1000,
                idempotency_key="race-inflight-key",
            )
            return "execute" if res.can_execute else "replay"
        except AppError as exc:
            if exc.code == "IDEMPOTENCY_CONFLICT":
                return exc.details.get("reason", "conflict")
            raise

    race_results = await asyncio.gather(*(race_call() for _ in range(10)))
    assert race_results.count("execute") == 1
    assert race_results.count("operation_in_progress") == 9

    # 2) Same rounded cost (0.0602 RUB) but different prompt tokens (10 vs 12) -> 409 conflict
    with pytest.raises(AppError) as exc_collision:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            estimated_prompt_tokens=12,
            max_output_tokens=1000,
            idempotency_key="race-inflight-key",
        )
    assert exc_collision.value.status_code == 409
    assert exc_collision.value.code == "IDEMPOTENCY_CONFLICT"
    assert exc_collision.value.details["reason"] == "parameters_mismatch"

    # 3) Different model/params -> 409 IDEMPOTENCY_CONFLICT
    with pytest.raises(AppError) as exc_diff_model:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=image_model_id,
            operation_type="image",
            provider_mode="mock",
            units=1,
            idempotency_key="race-inflight-key",
        )
    assert exc_diff_model.value.status_code == 409
    assert exc_diff_model.value.code == "IDEMPOTENCY_CONFLICT"

    # Fetch the winning ledger row
    winning = (
        await db_session.execute(
            select(UsageLedger).where(
                UsageLedger.workspace_id == ws_id,
                UsageLedger.user_id == user_id,
                UsageLedger.idempotency_key == "race-inflight-key",
            )
        )
    ).scalar_one()

    # 4) In unknown_outcome, duplicate retry with same params must also return 409 conflict
    await circuit_breaker.mark_unknown_outcome(db_session, winning.id, reason="timeout")
    with pytest.raises(AppError) as exc_unknown:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            estimated_prompt_tokens=10,
            max_output_tokens=1000,
            idempotency_key="race-inflight-key",
        )
    assert exc_unknown.value.status_code == 409
    assert exc_unknown.value.code == "IDEMPOTENCY_CONFLICT"
    assert exc_unknown.value.details["reason"] == "operation_outcome_unknown"

    # 5) Once settled, repeat request returns replay with can_execute=False (never re-runs provider)
    await circuit_breaker.settle(
        db_session, winning.id, prompt_tokens=10, completion_tokens=500
    )
    replay_settled = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=10,
        max_output_tokens=1000,
        idempotency_key="race-inflight-key",
    )
    assert replay_settled.ledger.id == winning.id
    assert replay_settled.is_replayed is True
    assert replay_settled.can_execute is False

    # 6) Once released, repeat request also returns replay with can_execute=False
    rel_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=10,
        max_output_tokens=500,
        idempotency_key="released-key-1",
    )
    await circuit_breaker.release(db_session, rel_res.ledger.id, reason="validation_error")
    replay_released = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=10,
        max_output_tokens=500,
        idempotency_key="released-key-1",
    )
    assert replay_released.ledger.id == rel_res.ledger.id
    assert replay_released.is_replayed is True
    assert replay_released.can_execute is False

    # 7) Independent user in same workspace can reuse the same idempotency_key
    second_user = User(
        login="second_idem_user",
        display_name="Second User",
        password_hash=hash_password("StrongPassword123!"),
    )
    db_session.add(second_user)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=ws_id, user_id=second_user.id, role="member"))
    await db_session.commit()

    other_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=second_user.id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=10,
        max_output_tokens=1000,
        idempotency_key="race-inflight-key",
    )
    assert other_res.can_execute is True
    assert other_res.ledger.id != winning.id


async def test_bug002_strict_validation_rejects_negative_nan_infinity_and_preserves_hold(
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """BUG-002 regression: reject negative, NaN, Infinity, bool, overflow; keep reserve held."""
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id, text_model_id = user.id, ws.id, text_model.id

    invalid_reserve_kwargs = [
        {"estimated_cost_rub": Decimal("-1.0000")},
        {"estimated_cost_rub": Decimal("NaN")},
        {"estimated_cost_rub": Decimal("Infinity")},
        {"estimated_cost_rub": Decimal("-Infinity")},
        {"estimated_cost_rub": Decimal("100000000.0000")},
        {"estimated_prompt_tokens": -5, "max_output_tokens": 100},
        {"estimated_prompt_tokens": True, "max_output_tokens": 100},
        {"estimated_prompt_tokens": 10, "max_output_tokens": 0},
        {"estimated_prompt_tokens": 10, "max_output_tokens": -10},
        {"estimated_prompt_tokens": 10, "max_output_tokens": 2_147_483_648},
    ]
    for kwargs in invalid_reserve_kwargs:
        with pytest.raises(AppError) as exc:
            await circuit_breaker.reserve(
                db_session,
                workspace_id=ws_id,
                user_id=user_id,
                model_id=text_model_id,
                operation_type="chat",
                provider_mode="mock",
                **kwargs,
            )
        assert exc.value.status_code == 400
        assert exc.value.code == "VALIDATION_ERROR"

    # Reserve 60.0000 RUB and attempt invalid settle() payloads -> hold MUST stay intact
    held = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("60.0000"),
        )
    ).ledger

    invalid_settle_kwargs = [
        {"prompt_tokens": -1_000_000, "completion_tokens": 10},
        {"prompt_tokens": 10, "completion_tokens": -1_000_000},
        {"units": -10},
        {"prompt_tokens": True},
        {"actual_cost_rub": Decimal("-5.0000")},
        {"actual_cost_rub": Decimal("NaN")},
        {"actual_cost_rub": Decimal("Infinity")},
        {"actual_cost_rub": Decimal("-Infinity")},
        {"actual_cost_rub": Decimal("100000000.0000")},
    ]
    for kwargs in invalid_settle_kwargs:
        with pytest.raises(AppError) as exc_s:
            await circuit_breaker.settle(db_session, held.id, **kwargs)
        assert exc_s.value.status_code == 400
        assert exc_s.value.code == "VALIDATION_ERROR"

    # Reservation must remain 'reserved' (never auto-released on bad provider data)
    still_held = await db_session.get(UsageLedger, held.id, populate_existing=True)
    assert still_held is not None
    assert still_held.status == "reserved"
    assert still_held.actual_cost_rub == Decimal("0.0000")

    # Quota remains blocked by the 60.0000 RUB hold
    with pytest.raises(AppError) as exc_quota:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("45.0000"),
        )
    assert exc_quota.value.status_code == 429

    # DB-level CHECK constraints block raw negative values even outside ORM
    async with session_factory() as raw_s:
        with pytest.raises(IntegrityError):
            await raw_s.execute(
                text("UPDATE usage_ledger SET actual_cost_rub = -1 WHERE id = :id"),
                {"id": held.id},
            )
            await raw_s.commit()


async def test_bug003_no_deadlock_under_concurrent_settle_reserve_sweep_live(
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """BUG-003 regression: zero AB-BA deadlocks under concurrent live settle/reserve/sweep."""
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user.daily_limit_rub = Decimal("2000.0000")
    ws.monthly_limit_rub = Decimal("2000.0000")
    await db_session.commit()

    stale_time = datetime.now(UTC) - timedelta(minutes=20)
    expired_ids: list[uuid.UUID] = []
    for _ in range(6):
        res = await circuit_breaker.reserve(
            session_factory,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="live",
            estimated_cost_rub=Decimal("10.0000"),
            now=stale_time,
        )
        expired_ids.append(res.ledger.id)

    async def do_settle(lid: uuid.UUID) -> str:
        await circuit_breaker.settle(
            session_factory, lid, prompt_tokens=1000, completion_tokens=500
        )
        return "settled"

    async def do_reserve() -> str:
        r = await circuit_breaker.reserve(
            session_factory,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="live",
            estimated_cost_rub=Decimal("5.0000"),
        )
        return f"reserved:{r.ledger.id}"

    async def do_sweep() -> str:
        count = await circuit_breaker.sweep_stale_reservations(
            session_factory, provider_mode="live"
        )
        return f"swept:{count}"

    async def do_mark_and_reconcile(lid: uuid.UUID) -> str:
        try:
            await circuit_breaker.mark_unknown_outcome(
                session_factory, lid, reason="timeout_race"
            )
            await circuit_breaker.reconcile_release(
                session_factory, lid, reconciliation_note="reconciled_after_race"
            )
            return "reconciled"
        except AppError as exc:
            if exc.code == "CONFLICT":
                return "conflict"
            raise

    tasks = [
        do_settle(expired_ids[0]),
        do_settle(expired_ids[1]),
        do_settle(expired_ids[2]),
        do_sweep(),
        do_reserve(),
        do_reserve(),
        do_mark_and_reconcile(expired_ids[3]),
        do_mark_and_reconcile(expired_ids[4]),
        do_sweep(),
        do_settle(expired_ids[5]),
    ]
    outcomes = await asyncio.gather(*tasks)
    assert outcomes.count("settled") == 4
    assert sum(1 for o in outcomes if o.startswith("reserved:")) == 2


async def test_bug004_autonomous_settle_and_emergency_stop_survive_outer_rollback(
    db_session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    test_settings: Settings,
) -> None:
    """BUG-004 regression: settled spend and emergency_stop survive outer session rollback."""
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user.daily_limit_rub = Decimal("3000.0000")
    ws.monthly_limit_rub = Decimal("3000.0000")
    await db_session.commit()

    live_res = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        provider_mode="live",
        estimated_cost_rub=Decimal("2495.0000"),
    )
    live_id = live_res.ledger.id

    # Begin an outer business transaction (e.g. saving chat metadata) that fails and rolls back
    outer_chat = Chat(
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        title="Should roll back",
    )
    db_session.add(outer_chat)
    await db_session.flush()
    chat_id = outer_chat.id

    settled = await circuit_breaker.settle(
        db_session, live_id, actual_cost_rub=Decimal("2500.0000")
    )
    assert settled.status == "settled"
    assert settled.overage_rub == Decimal("5.0000")

    # Simulate outer business transaction failure and rollback
    await db_session.rollback()

    # Verify in a completely fresh session: outer chat rolled back, settle & emergency_stop survived
    async with session_factory() as verify_session:
        assert await verify_session.get(Chat, chat_id) is None
        persisted_ledger = await verify_session.get(UsageLedger, live_id)
        persisted_limits = await verify_session.get(SystemLimits, 1)
        assert persisted_ledger is not None
        assert persisted_ledger.status == "settled"
        assert persisted_ledger.actual_cost_rub == Decimal("2500.0000")
        assert persisted_ledger.overage_rub == Decimal("5.0000")
        assert persisted_limits is not None
        assert persisted_limits.emergency_stop is True


async def test_mark_unknown_outcome_late_settle_overage_and_double_finalization_blocked(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id, text_model_id = user.id, ws.id, text_model.id

    ledger = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("60.0000"),
        )
    ).ledger
    ledger_id = ledger.id

    unknown = await circuit_breaker.mark_unknown_outcome(
        db_session, ledger_id, reason="http_read_timeout"
    )
    assert unknown.status == "unknown_outcome"
    assert unknown.reconciliation_note == "http_read_timeout"
    assert unknown.settled_at is None

    with pytest.raises(AppError) as exc_held:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=text_model_id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("50.0000"),
        )
    assert exc_held.value.status_code == 429
    assert exc_held.value.code == "LIMIT_EXCEEDED_USER"

    with pytest.raises(AppError) as exc_rel:
        await circuit_breaker.release(db_session, ledger_id)
    assert exc_rel.value.status_code == 409
    assert exc_rel.value.code == "CONFLICT"

    settled = await circuit_breaker.settle(
        db_session,
        ledger_id,
        prompt_tokens=100000,
        completion_tokens=1000000,
        actual_cost_rub=Decimal("65.5000"),
        reconciliation_note="late_provider_usage_callback",
    )
    assert settled.status == "settled"
    assert settled.actual_cost_rub == Decimal("65.5000")
    assert settled.overage_rub == Decimal("5.5000")
    assert settled.settled_at is not None

    for fn in (
        circuit_breaker.settle(db_session, ledger_id, actual_cost_rub=Decimal("1.0000")),
        circuit_breaker.release(db_session, ledger_id),
        circuit_breaker.reconcile_release(
            db_session, ledger_id, reconciliation_note="duplicate"
        ),
    ):
        with pytest.raises(AppError) as exc_dup:
            await fn
        assert exc_dup.value.status_code == 409
        assert exc_dup.value.code == "CONFLICT"


async def test_auto_emergency_stop_on_live_global_cap_but_not_mock(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user.daily_limit_rub = Decimal("3000.0000")
    ws.monthly_limit_rub = Decimal("3000.0000")
    await db_session.commit()

    mock_ledger = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("2500.0000"),
        )
    ).ledger
    await circuit_breaker.settle(
        db_session, mock_ledger.id, actual_cost_rub=Decimal("2500.0000")
    )
    limits = await db_session.get(SystemLimits, 1, populate_existing=True)
    assert limits is not None
    assert limits.emergency_stop is False

    live_ledger = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="live",
            estimated_cost_rub=Decimal("2495.0000"),
        )
    ).ledger
    await circuit_breaker.settle(
        db_session, live_ledger.id, actual_cost_rub=Decimal("2500.0000")
    )
    limits = await db_session.get(SystemLimits, 1, populate_existing=True)
    assert limits is not None
    assert limits.emergency_stop is True


async def test_usage_dashboard_holds_unknown_outcome_and_get_is_readonly(
    client: AsyncClient,
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "login": test_settings.seed_admin_login,
            "password": test_settings.seed_admin_password,
        },
    )
    assert login_resp.status_code == 200
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )

    l_mock = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("7.5000"),
        )
    ).ledger
    await circuit_breaker.mark_unknown_outcome(db_session, l_mock.id, reason="sse_disconnect")

    # Live unknown_outcome must NOT bleed into mock dashboard
    l_live = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="live",
            estimated_cost_rub=Decimal("40.0000"),
        )
    ).ledger
    await circuit_breaker.mark_unknown_outcome(db_session, l_live.id, reason="live_timeout")

    # Expired reserved row created last must remain 'reserved' after GET /me & GET /usage
    expired_mock = (
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws.id,
            user_id=user.id,
            model_id=text_model.id,
            operation_type="chat",
            provider_mode="mock",
            estimated_cost_rub=Decimal("5.0000"),
            now=datetime.now(UTC) - timedelta(minutes=20),
        )
    ).ledger

    me_resp = await client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["limits_summary"]["user_daily_spent_rub"] == "12.5000"

    resp = await client.get(f"/api/v1/workspaces/{ws.id}/usage")
    assert resp.status_code == 200
    quotas = resp.json()["quotas"]
    assert quotas["user_daily_spent_rub"] == "12.5000"
    assert quotas["user_daily_remaining_rub"] == "87.5000"
    assert quotas["workspace_monthly_spent_rub"] == "12.5000"
    assert quotas["global_spent_rub"] == "12.5000"

    still_reserved = await db_session.get(UsageLedger, expired_mock.id, populate_existing=True)
    assert still_reserved is not None
    assert still_reserved.status == "reserved"
