"""End-to-End User Lifecycle Integration Tests.

Validates:
Registration -> Login -> Profile Retrieval -> Profile Update ->
Token Refresh Rotation -> Password Change -> Re-auth -> Logout -> Invalidation.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_end_to_end_user_lifecycle(async_client: AsyncClient):
    email = "lifecycle_user@sentinelvoice.io"
    password = "InitialPassword!123"
    new_password = "UpdatedPassword!456"

    # 1. Registration
    reg_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Lifecycle Tester",
            "email": email,
            "password": password,
            "password_confirm": password,
            "accept_privacy_terms": True,
        },
    )
    assert reg_res.status_code == 201
    user_data = reg_res.json()["data"]
    assert user_data["email"] == email
    assert "hashed_password" not in user_data

    # 2. Login
    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    login_data = login_res.json()["data"]
    access_token = login_data["access_token"]
    refresh_token = login_data["refresh_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    # 3. Get Current User Profile
    me_res = await async_client.get("/api/v1/users/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["data"]["email"] == email

    # 4. Update Profile
    update_res = await async_client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"full_name": "Lifecycle Tester Updated"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["data"]["full_name"] == "Lifecycle Tester Updated"

    # 5. Token Refresh Rotation
    refresh_res = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_res.status_code == 200
    new_tokens = refresh_res.json()["data"]
    new_access_token = new_tokens["access_token"]
    new_refresh_token = new_tokens["refresh_token"]
    assert new_access_token != access_token
    assert new_refresh_token != refresh_token
    headers = {"Authorization": f"Bearer {new_access_token}"}

    # 6. Change Password (uses current_password)
    pw_res = await async_client.post(
        "/api/v1/users/change-password",
        headers=headers,
        json={
            "current_password": password,
            "new_password": new_password,
            "new_password_confirm": new_password,
        },
    )
    assert pw_res.status_code == 200

    # 7. Authenticate with New Password
    new_login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": new_password},
    )
    assert new_login_res.status_code == 200
    latest_token = new_login_res.json()["data"]["access_token"]
    latest_refresh = new_login_res.json()["data"]["refresh_token"]
    latest_headers = {"Authorization": f"Bearer {latest_token}"}

    # Old password must fail
    failed_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert failed_login.status_code == 401

    # 8. Logout
    logout_res = await async_client.post(
        "/api/v1/auth/logout",
        headers=latest_headers,
        json={"refresh_token": latest_refresh},
    )
    assert logout_res.status_code == 200

    # 9. Verify Refresh Token is Revoked
    post_logout_refresh = await async_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": latest_refresh},
    )
    assert post_logout_refresh.status_code == 401
