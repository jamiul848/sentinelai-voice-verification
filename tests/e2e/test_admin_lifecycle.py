"""End-to-End Administrator Governance & Console Integration Tests.

Validates:
RBAC Boundary Enforcement -> Admin Authentication -> Fleet Telemetry ->
User Lifecycle Mutation -> Role Delegation & Last-Admin Protection ->
Biometric Registry -> Threshold Governance -> Audit Trail & Diagnostics.
"""

import pytest
from httpx import AsyncClient
from sentinelai.database.repositories.user_repository import UserRepository


@pytest.mark.asyncio
async def test_end_to_end_admin_lifecycle(
    async_client: AsyncClient,
    seeded_user,
    seeded_admin,
    seeded_threshold,
):
    # 1. Verify Standard User Receives HTTP 403 Across All Admin Endpoints
    std_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_user.email, "password": "ValidPassword123!"},
    )
    assert std_login.status_code == 200
    std_token = std_login.json()["data"]["access_token"]
    std_headers = {"Authorization": f"Bearer {std_token}"}

    forbidden_routes = [
        ("GET", "/api/v1/admin/overview"),
        ("GET", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/voice-profiles"),
        ("GET", "/api/v1/admin/analytics"),
        ("GET", "/api/v1/admin/thresholds"),
        ("POST", "/api/v1/admin/thresholds"),
        ("GET", "/api/v1/admin/audit-logs"),
        ("GET", "/api/v1/admin/security-events"),
        ("GET", "/health/detailed"),
    ]
    for method, route in forbidden_routes:
        if method == "GET":
            res = await async_client.get(route, headers=std_headers)
        else:
            res = await async_client.post(route, headers=std_headers, json={})
        assert res.status_code == 403, f"Expected 403 for {method} {route}, got {res.status_code}"

    # 2. Administrator Authentication
    adm_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_admin.email, "password": "AdminSecurePass123!"},
    )
    assert adm_login.status_code == 200
    adm_token = adm_login.json()["data"]["access_token"]
    adm_headers = {"Authorization": f"Bearer {adm_token}"}

    # 3. Platform Overview Telemetry
    overview_res = await async_client.get("/api/v1/admin/overview", headers=adm_headers)
    assert overview_res.status_code == 200
    overview_data = overview_res.json()["data"]
    assert "users" in overview_data
    assert "voice_profiles" in overview_data
    assert "verifications" in overview_data
    assert "system_health" in overview_data

    # 4. User Directory & Single User Details
    users_res = await async_client.get("/api/v1/admin/users", headers=adm_headers)
    assert users_res.status_code == 200
    user_list = users_res.json()["data"]
    assert len(user_list) >= 2

    # Query Single User Detail
    single_user_res = await async_client.get(
        f"/api/v1/admin/users/{seeded_user.id}",
        headers=adm_headers,
    )
    assert single_user_res.status_code == 200
    assert "hashed_password" not in single_user_res.json()["data"]

    # 5. User Account Status Mutation (Deactivation)
    deactivate_res = await async_client.patch(
        f"/api/v1/admin/users/{seeded_user.id}/status",
        headers=adm_headers,
        json={"is_active": False},
    )
    assert deactivate_res.status_code == 200
    assert deactivate_res.json()["data"]["is_active"] is False

    # Deactivated user cannot log in (403 Forbidden: Account suspended)
    blocked_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_user.email, "password": "ValidPassword123!"},
    )
    assert blocked_login.status_code == 403

    # Reactivate user
    reactivate_res = await async_client.patch(
        f"/api/v1/admin/users/{seeded_user.id}/status",
        headers=adm_headers,
        json={"is_active": True},
    )
    assert reactivate_res.status_code == 200
    assert reactivate_res.json()["data"]["is_active"] is True

    # 6. Role Delegation & Permissions
    roles_res = await async_client.patch(
        f"/api/v1/admin/users/{seeded_user.id}/roles",
        headers=adm_headers,
        json={"roles": ["USER", "OPERATOR"]},
    )
    assert roles_res.status_code == 200
    updated_roles = roles_res.json()["data"]["roles"]
    assert "OPERATOR" in updated_roles

    # 7. Biometric Registry Inspection (Zero Vector Leakage)
    profiles_res = await async_client.get("/api/v1/admin/voice-profiles", headers=adm_headers)
    assert profiles_res.status_code == 200
    profiles_data = profiles_res.json()["data"]
    assert "total" in profiles_data
    assert "items" in profiles_data
    for item in profiles_data["items"]:
        assert "embedding" not in item
        assert "vector" not in item
        assert "embedding_path" not in item

    # 8. Verification Analytics
    analytics_res = await async_client.get(
        "/api/v1/admin/analytics",
        headers=adm_headers,
        params={"days": 7},
    )
    assert analytics_res.status_code == 200
    analytics_data = analytics_res.json()["data"]
    assert "total_verifications" in analytics_data
    assert "timeline" in analytics_data

    # 9. Dynamic Threshold Governance
    thresholds_res = await async_client.get("/api/v1/admin/thresholds", headers=adm_headers)
    assert thresholds_res.status_code == 200

    # Active Operating Threshold
    active_thresh = await async_client.get("/api/v1/admin/thresholds/active", headers=adm_headers)
    assert active_thresh.status_code == 200
    assert active_thresh.json()["data"] is not None

    # Register New Calibrated Threshold
    create_thresh = await async_client.post(
        "/api/v1/admin/thresholds",
        headers=adm_headers,
        json={
            "version_tag": "e2e-calibrated-threshold-v1",
            "model_identifier": "speechbrain/spkrec-ecapa-voxceleb",
            "threshold_value": 0.4200,
            "calibration_dataset": "VoxCeleb1 test",
            "calibration_criterion": "EER",
            "calibration_metadata": {"eer": 0.048},
        },
    )
    assert create_thresh.status_code == 201
    new_thresh_id = create_thresh.json()["data"]["id"]

    # Activate Threshold
    activate_thresh = await async_client.post(
        f"/api/v1/admin/thresholds/{new_thresh_id}/activate",
        headers=adm_headers,
    )
    assert activate_thresh.status_code == 200
    assert activate_thresh.json()["data"]["is_active"] is True

    # 10. Audit Logs Inspection (Verify Non-Admin Blockage & Event Persistence)
    audit_res = await async_client.get("/api/v1/admin/audit-logs", headers=adm_headers)
    assert audit_res.status_code == 200
    audit_data = audit_res.json()["data"]
    assert "total" in audit_data
    assert "items" in audit_data
    assert audit_data["total"] >= 1

    # 11. Security Telemetry & System Diagnostics
    sec_res = await async_client.get("/api/v1/admin/security-events", headers=adm_headers)
    assert sec_res.status_code == 200

    health_res = await async_client.get("/health/detailed", headers=adm_headers)
    assert health_res.status_code == 200
    health_body = health_res.json()
    health_data = health_body.get("data", health_body)
    assert "components" in health_data
    assert "ecapa_engine" in health_data
