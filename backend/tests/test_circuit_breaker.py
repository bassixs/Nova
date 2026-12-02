"""Tests for 3-level Circuit Breaker, Reserve->Settle/Release, mock/live isolation, and races."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import hash_password
from app.db.models import ModelRecord, SystemLimits, UsageLedger, User, Workspace, WorkspaceMember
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
    ledger1 = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("5.0000"),
        provider_mode="mock",
    )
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
    ledger2 = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("10.0000"),
        provider_mode="mock",
    )
    released = await circuit_breaker.release(db_session, ledger2.id)
    assert released.status == "released"
    assert released.actual_cost_rub == Decimal("0.0000")

    # Stale reservation (>10 minutes) moves to unknown_outcome and keeps holding quota
    stale_time = datetime.now(UTC) - timedelta(minutes=15)
    stale_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("99.0000"),
        provider_mode="mock",
        now=stale_time,
    )
    stale_id = stale_ledger.id
    # A small reserve commits the sweep: 99.0000 moves to unknown_outcome (not released)
    small_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("0.5000"),
        provider_mode="mock",
    )
    assert small_ledger.status == "reserved"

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

    fresh_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        estimated_cost_rub=Decimal("99.0000"),
        provider_mode="mock",
    )
    assert fresh_ledger.status == "reserved"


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
    # Record 2490.0000 settled spend by other_user in mock mode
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

    # Saturate entire 2500.0000 global budget in LIVE mode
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

    # MOCK mode must remain completely unaffected and allow reserving within mock limits
    mock_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        estimated_cost_rub=Decimal("50.0000"),
        provider_mode="mock",
    )
    assert mock_ledger.status == "reserved"
    assert mock_ledger.provider_mode == "mock"

    # LIVE mode is blocked at user/global cap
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
        async with session_factory() as s:
            try:
                await circuit_breaker.reserve(
                    s,
                    workspace_id=ws.id,
                    user_id=user.id,
                    model_id=text_model.id,
                    operation_type="chat",
                    estimated_cost_rub=Decimal("3.0000"),
                    provider_mode="mock",
                )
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

    # Reserve and settle 1 text + 1 image in mock, plus 1 unrelated live entry
    l1 = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        estimated_cost_rub=Decimal("5.0000"),
        provider_mode="mock",
    )
    await circuit_breaker.settle(
        db_session, l1.id, prompt_tokens=100000, completion_tokens=50000
    )  # 1.5 + 3.0 = 4.5000

    l2 = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=image_model.id,
        operation_type="image",
        estimated_cost_rub=Decimal("1.5000"),
        provider_mode="mock",
    )
    await circuit_breaker.settle(db_session, l2.id, units=1)  # 1.5000

    # Live entry must be ignored in mock dashboard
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

    # Text: 2000 * 15/1M + 4000 * 60/1M = 0.0300 + 0.2400 = 0.2700 RUB
    expected_text = circuit_breaker.estimate_max_cost_rub(
        text_model,
        estimated_prompt_tokens=2000,
        max_output_tokens=4000,
    )
    assert expected_text == Decimal("0.2700")

    # Small fractional text cost rounds UP conservatively (ROUND_CEILING)
    ceil_cost = circuit_breaker.estimate_max_cost_rub(
        text_model,
        estimated_prompt_tokens=1,
        max_output_tokens=1,
    )
    assert ceil_cost == Decimal("0.0001")

    # Image: 2 units * 1.5000 = 3.0000 RUB
    expected_image = circuit_breaker.estimate_max_cost_rub(image_model, units=2)
    assert expected_image == Decimal("3.0000")

    now = datetime.now(UTC)
    text_ledger = await circuit_breaker.reserve(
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
    assert text_ledger.reserved_cost_rub == Decimal("0.2700")
    assert text_ledger.max_output_tokens == 4000
    assert text_ledger.expires_at == now + timedelta(minutes=10)

    img_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=image_model_id,
        operation_type="image",
        provider_mode="mock",
        units=2,
        now=now,
    )
    assert img_ledger.reserved_cost_rub == Decimal("3.0000")


async def test_idempotency_key_returns_existing_and_detects_conflict(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, image_model, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id = user.id, ws.id
    text_model_id, image_model_id = text_model.id, image_model.id

    first = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=1000,
        max_output_tokens=2000,
        idempotency_key="retry-key-001",
    )
    first_id = first.id
    second = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=1000,
        max_output_tokens=2000,
        idempotency_key="retry-key-001",
    )
    assert second.id == first_id

    # Different parameters with same idempotency_key -> 409 IDEMPOTENCY_CONFLICT
    with pytest.raises(AppError) as exc_conflict:
        await circuit_breaker.reserve(
            db_session,
            workspace_id=ws_id,
            user_id=user_id,
            model_id=image_model_id,
            operation_type="image",
            provider_mode="mock",
            units=1,
            idempotency_key="retry-key-001",
        )
    assert exc_conflict.value.status_code == 409
    assert exc_conflict.value.code == "IDEMPOTENCY_CONFLICT"

    # Different user in same workspace can use the same key independently
    second_user = User(
        login="second_idem_user",
        display_name="Second User",
        password_hash=hash_password("StrongPassword123!"),
    )
    db_session.add(second_user)
    await db_session.flush()
    db_session.add(WorkspaceMember(workspace_id=ws_id, user_id=second_user.id, role="member"))
    await db_session.commit()

    other_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=second_user.id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_prompt_tokens=1000,
        max_output_tokens=2000,
        idempotency_key="retry-key-001",
    )
    assert other_ledger.id != first_id


async def test_mark_unknown_outcome_late_settle_overage_and_double_finalization_blocked(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user, ws, text_model, _, _ = await _get_admin_context(
        db_session, test_settings.seed_admin_login
    )
    user_id, ws_id, text_model_id = user.id, ws.id, text_model.id

    ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws_id,
        user_id=user_id,
        model_id=text_model_id,
        operation_type="chat",
        provider_mode="mock",
        estimated_cost_rub=Decimal("60.0000"),
    )
    ledger_id = ledger.id

    # Simulate HTTP timeout -> unknown_outcome holds reserved_cost_rub (60.0000)
    unknown = await circuit_breaker.mark_unknown_outcome(
        db_session, ledger_id, reason="http_read_timeout"
    )
    assert unknown.status == "unknown_outcome"
    assert unknown.reconciliation_note == "http_read_timeout"
    assert unknown.settled_at is None

    # Another 50.0000 reserve must fail (60 + 50 > 100 user daily limit)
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

    # Cannot call plain release() on unknown_outcome (must use reconcile_release or settle)
    with pytest.raises(AppError) as exc_rel:
        await circuit_breaker.release(db_session, ledger_id)
    assert exc_rel.value.status_code == 409
    assert exc_rel.value.code == "CONFLICT"

    # Late response arrives with higher actual cost -> settle from unknown_outcome records overage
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

    # Repeat settle / release / reconcile_release must all fail with 409 CONFLICT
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

    # 1) Reaching 2500.0000 in MOCK mode must NOT trigger emergency_stop
    mock_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        provider_mode="mock",
        estimated_cost_rub=Decimal("2500.0000"),
    )
    await circuit_breaker.settle(
        db_session, mock_ledger.id, actual_cost_rub=Decimal("2500.0000")
    )
    limits = await db_session.get(SystemLimits, 1)
    assert limits is not None
    assert limits.emergency_stop is False

    # 2) Reaching global_budget_cap_rub in LIVE mode triggers emergency_stop = True
    live_ledger = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        provider_mode="live",
        estimated_cost_rub=Decimal("2495.0000"),
    )
    await circuit_breaker.settle(
        db_session, live_ledger.id, actual_cost_rub=Decimal("2500.0000")
    )
    await db_session.refresh(limits)
    assert limits.emergency_stop is True


async def test_usage_dashboard_holds_unknown_outcome_in_quotas(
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

    l_mock = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        provider_mode="mock",
        estimated_cost_rub=Decimal("12.5000"),
    )
    await circuit_breaker.mark_unknown_outcome(db_session, l_mock.id, reason="sse_disconnect")

    # Live unknown_outcome must NOT bleed into mock dashboard
    l_live = await circuit_breaker.reserve(
        db_session,
        workspace_id=ws.id,
        user_id=user.id,
        model_id=text_model.id,
        operation_type="chat",
        provider_mode="live",
        estimated_cost_rub=Decimal("40.0000"),
    )
    await circuit_breaker.mark_unknown_outcome(db_session, l_live.id, reason="live_timeout")

    resp = await client.get(f"/api/v1/workspaces/{ws.id}/usage")
    assert resp.status_code == 200
    quotas = resp.json()["quotas"]
    assert quotas["user_daily_spent_rub"] == "12.5000"
    assert quotas["user_daily_remaining_rub"] == "87.5000"
    assert quotas["workspace_monthly_spent_rub"] == "12.5000"
    assert quotas["global_spent_rub"] == "12.5000"
