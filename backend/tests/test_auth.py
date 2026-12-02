"""Tests for invite-only registration, Argon2id login, HttpOnly cookies, and logout."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_invite_token
from app.db.models import Invite


async def test_register_requires_invite_in_invite_only_mode(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "user_no_invite",
            "display_name": "No Invite",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 403
    body = resp.json()
    assert body["error"]["code"] == "REGISTRATION_INVITE_REQUIRED"
    assert body["error"]["request_id"].startswith("req_")


async def test_register_rejects_invalid_alpha_invite_code(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "user_bad_code",
            "display_name": "Bad Code",
            "password": "StrongPassword123!",
            "alpha_invite_code": "WRONG-CODE",
        },
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "INVITE_INVALID"


async def test_register_with_alpha_code_sets_httponly_cookie_and_personal_workspace(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "Kaluga_Analyst_01",
            "display_name": "Аналитик 01",
            "password": "StrongPassword123!",
            "alpha_invite_code": test_settings.alpha_invite_code,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["login"] == "kaluga_analyst_01"
    assert data["user"]["is_superadmin"] is False
    assert len(data["workspaces"]) == 1
    assert data["workspaces"][0]["type"] == "personal"
    assert data["workspaces"][0]["role"] == "admin"
    assert data["limits_summary"]["provider_mode"] == "mock"
    assert data["limits_summary"]["global_budget_cap_rub"] == "2500.0000"

    set_cookie = resp.headers.get("set-cookie", "")
    assert "novalab_session=" in set_cookie
    assert "httponly" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()

    # Duplicate login (case-insensitive) -> 409 CONFLICT
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "kaluga_analyst_01",
            "display_name": "Dup",
            "password": "StrongPassword123!",
            "alpha_invite_code": test_settings.alpha_invite_code,
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "CONFLICT"


async def test_register_with_org_invite_token_and_expiry_checks(
    client: AsyncClient,
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    # Login as seeded admin and create an organization workspace + invite
    await client.post(
        "/api/v1/auth/login",
        json={
            "login": test_settings.seed_admin_login,
            "password": test_settings.seed_admin_password,
        },
    )
    ws_resp = await client.post("/api/v1/workspaces", json={"name": "Минцифры Калуга"})
    assert ws_resp.status_code == 201
    org_id = ws_resp.json()["id"]

    inv_resp = await client.post(
        f"/api/v1/workspaces/{org_id}/invites",
        json={"role": "member", "max_uses": 1, "expires_in_hours": 24},
    )
    assert inv_resp.status_code == 201
    invite_token = inv_resp.json()["invite_token"]
    await client.post("/api/v1/auth/logout")

    # Register new user with invite_token (no alpha_invite_code)
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "org_member_1",
            "display_name": "Member 1",
            "password": "StrongPassword123!",
            "invite_token": invite_token,
        },
    )
    assert reg.status_code == 201
    ws_types = {w["type"]: w for w in reg.json()["workspaces"]}
    assert "personal" in ws_types
    assert "organization" in ws_types
    assert ws_types["organization"]["id"] == org_id
    assert ws_types["organization"]["role"] == "member"
    await client.post("/api/v1/auth/logout")

    # Exhausted invite (max_uses=1 already used) -> 403 INVITE_EXPIRED
    exhausted = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "org_member_2",
            "display_name": "Member 2",
            "password": "StrongPassword123!",
            "invite_token": invite_token,
        },
    )
    assert exhausted.status_code == 403
    assert exhausted.json()["error"]["code"] == "INVITE_EXPIRED"

    # Expired by timestamp -> 403 INVITE_EXPIRED
    inv_row = (
        await db_session.execute(
            select(Invite).where(Invite.token_hash == hash_invite_token(invite_token))
        )
    ).scalar_one()
    inv_row.used_count = 0
    inv_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()

    expired = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "org_member_3",
            "display_name": "Member 3",
            "password": "StrongPassword123!",
            "invite_token": invite_token,
        },
    )
    assert expired.status_code == 403
    assert expired.json()["error"]["code"] == "INVITE_EXPIRED"


async def test_login_logout_me_and_validation_error_format(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    # Validation error returns 400 VALIDATION_ERROR per api-contracts.md
    bad_req = await client.post(
        "/api/v1/auth/register",
        json={
            "login": "ab",
            "display_name": "Short",
            "password": "123",
            "alpha_invite_code": test_settings.alpha_invite_code,
        },
    )
    assert bad_req.status_code == 400
    assert bad_req.json()["error"]["code"] == "VALIDATION_ERROR"

    # Wrong password -> 401 INVALID_CREDENTIALS
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"login": test_settings.seed_admin_login, "password": "wrong-password"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Valid login -> capture cookie, check /me, logout, ensure old cookie is rejected
    ok_login = await client.post(
        "/api/v1/auth/login",
        json={
            "login": test_settings.seed_admin_login,
            "password": test_settings.seed_admin_password,
        },
    )
    assert ok_login.status_code == 200
    cookie_value = client.cookies.get("novalab_session")
    assert cookie_value is not None

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["is_superadmin"] is True

    logout_resp = await client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 204

    # Replay revoked cookie -> 401 UNAUTHORIZED
    client.cookies.set("novalab_session", cookie_value)
    replay = await client.get("/api/v1/auth/me")
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "UNAUTHORIZED"
