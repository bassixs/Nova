"""Tests for workspace CRUD, strict workspace_id isolation, roles, invites, and limits."""

from collections.abc import Callable

from httpx import AsyncClient

from app.core.config import Settings


async def _register_and_client(
    make_client: Callable[[], AsyncClient],
    login: str,
    alpha_code: str,
) -> tuple[AsyncClient, dict]:
    c = make_client()
    resp = await c.post(
        "/api/v1/auth/register",
        json={
            "login": login,
            "display_name": login,
            "password": "StrongPassword123!",
            "alpha_invite_code": alpha_code,
        },
    )
    assert resp.status_code == 201
    return c, resp.json()


async def test_workspace_isolation_returns_403_for_non_member(
    make_client: Callable[[], AsyncClient],
    test_settings: Settings,
) -> None:
    owner_client, owner_data = await _register_and_client(
        make_client, "ws_owner", test_settings.alpha_invite_code
    )
    outsider_client, _ = await _register_and_client(
        make_client, "ws_outsider", test_settings.alpha_invite_code
    )
    try:
        ws_resp = await owner_client.post(
            "/api/v1/workspaces",
            json={"name": "Secret Gov Pilot"},
        )
        assert ws_resp.status_code == 201
        org_id = ws_resp.json()["id"]
        owner_id = owner_data["user"]["id"]

        inv_resp = await owner_client.post(
            f"/api/v1/workspaces/{org_id}/invites",
            json={"role": "member", "max_uses": 2, "expires_in_hours": 24},
        )
        assert inv_resp.status_code == 201
        invite_id = inv_resp.json()["id"]

        # Every /workspaces/{workspace_id}/... endpoint must return 403 FORBIDDEN_WORKSPACE
        checks = [
            await outsider_client.get(f"/api/v1/workspaces/{org_id}/members"),
            await outsider_client.patch(
                f"/api/v1/workspaces/{org_id}/members/{owner_id}",
                json={"role": "member"},
            ),
            await outsider_client.delete(f"/api/v1/workspaces/{org_id}/members/{owner_id}"),
            await outsider_client.post(
                f"/api/v1/workspaces/{org_id}/invites",
                json={"role": "member"},
            ),
            await outsider_client.get(f"/api/v1/workspaces/{org_id}/invites"),
            await outsider_client.delete(f"/api/v1/workspaces/{org_id}/invites/{invite_id}"),
            await outsider_client.get(f"/api/v1/workspaces/{org_id}/usage"),
            await outsider_client.patch(
                f"/api/v1/workspaces/{org_id}/limits",
                json={"monthly_limit_rub": "100.0000"},
            ),
        ]
        for resp in checks:
            assert resp.status_code == 403
            assert resp.json()["error"]["code"] == "FORBIDDEN_WORKSPACE"
    finally:
        await owner_client.aclose()
        await outsider_client.aclose()


async def test_member_roles_invites_and_limits_validation(
    make_client: Callable[[], AsyncClient],
    test_settings: Settings,
) -> None:
    admin_client, admin_data = await _register_and_client(
        make_client, "org_admin", test_settings.alpha_invite_code
    )
    member_client, member_data = await _register_and_client(
        make_client, "org_user", test_settings.alpha_invite_code
    )
    third_client, _ = await _register_and_client(
        make_client, "org_third", test_settings.alpha_invite_code
    )
    try:
        admin_id = admin_data["user"]["id"]
        member_id = member_data["user"]["id"]
        personal_id = admin_data["workspaces"][0]["id"]

        # Cannot create invite in Personal workspace
        personal_inv = await admin_client.post(
            f"/api/v1/workspaces/{personal_id}/invites",
            json={"role": "member"},
        )
        assert personal_inv.status_code == 409
        assert personal_inv.json()["error"]["code"] == "CONFLICT"

        # Create Organization workspace
        ws_resp = await admin_client.post(
            "/api/v1/workspaces",
            json={"name": "Калуга Пилот"},
        )
        assert ws_resp.status_code == 201
        org = ws_resp.json()
        assert org["type"] == "organization"
        assert org["role"] == "admin"
        assert org["monthly_limit_rub"] == "500.0000"
        org_id = org["id"]

        # Create invite with max_uses=1
        inv_resp = await admin_client.post(
            f"/api/v1/workspaces/{org_id}/invites",
            json={"role": "member", "max_uses": 1, "expires_in_hours": 48},
        )
        assert inv_resp.status_code == 201
        raw_token = inv_resp.json()["invite_token"]
        invite_id = inv_resp.json()["id"]

        # GET /invites must never expose raw invite_token or token_hash
        list_inv = await admin_client.get(f"/api/v1/workspaces/{org_id}/invites")
        assert list_inv.status_code == 200
        assert len(list_inv.json()["items"]) == 1
        assert "invite_token" not in list_inv.json()["items"][0]
        assert "token_hash" not in list_inv.json()["items"][0]

        # Member accepts invite
        accept_resp = await member_client.post(f"/api/v1/invites/{raw_token}/accept")
        assert accept_resp.status_code == 200
        assert accept_resp.json()["id"] == org_id
        assert accept_resp.json()["role"] == "member"

        # Re-accepting by same member -> 409 CONFLICT
        dup_accept = await member_client.post(f"/api/v1/invites/{raw_token}/accept")
        assert dup_accept.status_code == 409

        # Third user trying exhausted invite -> 403 INVITE_EXPIRED
        third_accept = await third_client.post(f"/api/v1/invites/{raw_token}/accept")
        assert third_accept.status_code == 403
        assert third_accept.json()["error"]["code"] == "INVITE_EXPIRED"

        # Member can read members & usage, but gets 403 FORBIDDEN_ROLE on admin endpoints
        assert (await member_client.get(f"/api/v1/workspaces/{org_id}/members")).status_code == 200
        assert (await member_client.get(f"/api/v1/workspaces/{org_id}/usage")).status_code == 200

        forbidden_calls = [
            await member_client.patch(
                f"/api/v1/workspaces/{org_id}/members/{admin_id}",
                json={"role": "member"},
            ),
            await member_client.delete(f"/api/v1/workspaces/{org_id}/members/{admin_id}"),
            await member_client.post(
                f"/api/v1/workspaces/{org_id}/invites",
                json={"role": "member"},
            ),
            await member_client.get(f"/api/v1/workspaces/{org_id}/invites"),
            await member_client.delete(f"/api/v1/workspaces/{org_id}/invites/{invite_id}"),
            await member_client.patch(
                f"/api/v1/workspaces/{org_id}/limits",
                json={"monthly_limit_rub": "200.0000"},
            ),
        ]
        for r in forbidden_calls:
            assert r.status_code == 403
            assert r.json()["error"]["code"] == "FORBIDDEN_ROLE"

        # Admin cannot demote or delete the sole admin
        demote_self = await admin_client.patch(
            f"/api/v1/workspaces/{org_id}/members/{admin_id}",
            json={"role": "member"},
        )
        assert demote_self.status_code == 409

        delete_self = await admin_client.delete(
            f"/api/v1/workspaces/{org_id}/members/{admin_id}"
        )
        assert delete_self.status_code == 409

        # Admin updates member override, then clears it to null
        patch_member = await admin_client.patch(
            f"/api/v1/workspaces/{org_id}/members/{member_id}",
            json={"user_limit_override_rub": "25.5000"},
        )
        assert patch_member.status_code == 200
        assert patch_member.json()["user_limit_override_rub"] == "25.5000"

        clear_override = await admin_client.patch(
            f"/api/v1/workspaces/{org_id}/members/{member_id}",
            json={"user_limit_override_rub": None},
        )
        assert clear_override.status_code == 200
        assert clear_override.json()["user_limit_override_rub"] is None

        # PATCH /limits rejects > global_budget_cap_rub (2500.0000)
        too_high = await admin_client.patch(
            f"/api/v1/workspaces/{org_id}/limits",
            json={"monthly_limit_rub": "2600.0000"},
        )
        assert too_high.status_code == 400
        assert too_high.json()["error"]["code"] == "VALIDATION_ERROR"

        ok_limit = await admin_client.patch(
            f"/api/v1/workspaces/{org_id}/limits",
            json={"monthly_limit_rub": "750.0000"},
        )
        assert ok_limit.status_code == 200
        assert ok_limit.json()["monthly_limit_rub"] == "750.0000"

        # Revoke a second invite and verify accept fails with INVITE_INVALID
        inv2 = await admin_client.post(
            f"/api/v1/workspaces/{org_id}/invites",
            json={"role": "member", "max_uses": 5, "expires_in_hours": 24},
        )
        assert inv2.status_code == 201
        inv2_id = inv2.json()["id"]
        inv2_token = inv2.json()["invite_token"]

        del_inv = await admin_client.delete(f"/api/v1/workspaces/{org_id}/invites/{inv2_id}")
        assert del_inv.status_code == 204

        revoked_accept = await third_client.post(f"/api/v1/invites/{inv2_token}/accept")
        assert revoked_accept.status_code == 403
        assert revoked_accept.json()["error"]["code"] == "INVITE_INVALID"

        # Remove member -> 204, subsequent access -> 403 FORBIDDEN_WORKSPACE
        rem = await admin_client.delete(f"/api/v1/workspaces/{org_id}/members/{member_id}")
        assert rem.status_code == 204
        after_rem = await member_client.get(f"/api/v1/workspaces/{org_id}/members")
        assert after_rem.status_code == 403
        assert after_rem.json()["error"]["code"] == "FORBIDDEN_WORKSPACE"
    finally:
        await admin_client.aclose()
        await member_client.aclose()
        await third_client.aclose()
