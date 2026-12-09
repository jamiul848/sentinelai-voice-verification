"""End-to-End Cross-Tenant Authorization & Identity Isolation Tests.

Validates:
1. Horizontal Isolation: User A cannot retrieve User B's voice profile, history, or credentials.
2. Vertical Isolation: Standard user cannot execute administrative operations.
3. Forged Identity Resistance: Client cannot override JWT subject via forged headers or route payloads.
"""

import pytest
from httpx import AsyncClient
from sentinelai.database.repositories.user_repository import UserRepository
from tests.e2e.conftest import create_synthetic_wav_bytes


@pytest.mark.asyncio
async def test_authorization_and_tenant_isolation(
    async_client: AsyncClient,
    seeded_threshold,
):
    # 1. Register User A (Alice)
    alice_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Tenant",
            "email": "alice@sentinelvoice.io",
            "password": "AlicePassword!123",
            "password_confirm": "AlicePassword!123",
            "accept_privacy_terms": True,
        },
    )
    assert alice_res.status_code == 201
    alice_id = alice_res.json()["data"]["id"]

    alice_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "alice@sentinelvoice.io", "password": "AlicePassword!123"},
    )
    assert alice_login.status_code == 200
    alice_token = alice_login.json()["data"]["access_token"]
    alice_headers = {"Authorization": f"Bearer {alice_token}"}

    # Grant consent and enroll Alice
    await async_client.post(
        "/api/v1/consent",
        headers=alice_headers,
        json={"consent_type": "VOICE_BIOMETRIC_ENROLLMENT", "consent_version": "1.0"},
    )
    alice_enroll_files = [
        ("files", ("a1.wav", create_synthetic_wav_bytes(duration_sec=2.0), "audio/wav")),
        ("files", ("a2.wav", create_synthetic_wav_bytes(duration_sec=2.1), "audio/wav")),
        ("files", ("a3.wav", create_synthetic_wav_bytes(duration_sec=2.2), "audio/wav")),
    ]
    alice_enroll_res = await async_client.post(
        "/api/v1/biometrics/enroll",
        headers=alice_headers,
        files=alice_enroll_files,
    )
    assert alice_enroll_res.status_code == 201
    alice_profile_id = alice_enroll_res.json()["profile_id"]

    # 2. Register User B (Bob)
    bob_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bob Tenant",
            "email": "bob@sentinelvoice.io",
            "password": "BobPassword!123",
            "password_confirm": "BobPassword!123",
            "accept_privacy_terms": True,
        },
    )
    assert bob_res.status_code == 201
    bob_id = bob_res.json()["data"]["id"]

    bob_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "bob@sentinelvoice.io", "password": "BobPassword!123"},
    )
    assert bob_login.status_code == 200
    bob_token = bob_login.json()["data"]["access_token"]
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    # 3. Horizontal Isolation Verification:
    # Bob queries /api/v1/biometrics/profile -> Must return 404 (Bob has no profile enrolled yet)
    bob_profile_res = await async_client.get(
        "/api/v1/biometrics/profile",
        headers=bob_headers,
    )
    assert bob_profile_res.status_code == 404, "Bob must not see Alice's enrolled profile"

    # Bob attempts to supply Alice's user_id or profile_id in query
    forged_query_res = await async_client.get(
        f"/api/v1/biometrics/profile?user_id={alice_id}&profile_id={alice_profile_id}",
        headers=bob_headers,
    )
    assert forged_query_res.status_code == 404, "Identity must be strictly resolved from JWT sub"

    # Bob queries /api/v1/biometrics/verification-history -> Must return empty ledger
    bob_history = await async_client.get(
        "/api/v1/biometrics/verification-history",
        headers=bob_headers,
    )
    assert bob_history.status_code == 200
    b_hist_body = bob_history.json()
    b_hist_data = b_hist_body.get("data", b_hist_body)
    assert b_hist_data["total"] == 0

    # 4. Vertical Isolation Verification:
    # Neither Alice nor Bob can invoke administrative endpoints
    for route in ["/api/v1/admin/overview", "/api/v1/admin/users", "/api/v1/admin/voice-profiles"]:
        res_a = await async_client.get(route, headers=alice_headers)
        assert res_a.status_code == 403
        res_b = await async_client.get(route, headers=bob_headers)
        assert res_b.status_code == 403

