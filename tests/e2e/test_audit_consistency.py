"""End-to-End Audit Trail Consistency & Sensitive Parameter Redaction Tests.

Validates:
1. Administrative actions write immutable events into audit ledger.
2. Sensitive credentials (passwords, tokens, vectors) are redacted.
3. Standard users cannot read audit log records.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_audit_ledger_consistency_and_redaction(
    async_client: AsyncClient,
    seeded_user,
    seeded_admin,
    seeded_threshold,
):
    # 1. Standard user receives 403 Forbidden on audit logs
    std_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_user.email, "password": "ValidPassword123!"},
    )
    assert std_login.status_code == 200
    std_token = std_login.json()["data"]["access_token"]
    std_headers = {"Authorization": f"Bearer {std_token}"}

    forbidden_res = await async_client.get("/api/v1/admin/audit-logs", headers=std_headers)
    assert forbidden_res.status_code == 403

    # 2. Admin logs in
    adm_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_admin.email, "password": "AdminSecurePass123!"},
    )
    assert adm_login.status_code == 200
    adm_token = adm_login.json()["data"]["access_token"]
    adm_headers = {"Authorization": f"Bearer {adm_token}"}

    # 3. Perform Administrative Operations to Generate Audit Records
    # Mutation A: User status deactivation
    await async_client.patch(
        f"/api/v1/admin/users/{seeded_user.id}/status",
        headers=adm_headers,
        json={"is_active": False},
    )

    # Mutation B: Role update
    await async_client.patch(
        f"/api/v1/admin/users/{seeded_user.id}/roles",
        headers=adm_headers,
        json={"roles": ["USER", "OPERATOR"]},
    )

    # Mutation C: Threshold registration and activation
    thresh_create = await async_client.post(
        "/api/v1/admin/thresholds",
        headers=adm_headers,
        json={
            "version_tag": "audit-test-thresh-v1",
            "model_identifier": "speechbrain/spkrec-ecapa-voxceleb",
            "threshold_value": 0.4150,
            "calibration_dataset": "VoxCeleb1",
            "calibration_criterion": "EER",
            "calibration_metadata": {"test": True},
        },
    )
    assert thresh_create.status_code == 201
    thresh_id = thresh_create.json()["data"]["id"]

    await async_client.post(
        f"/api/v1/admin/thresholds/{thresh_id}/activate",
        headers=adm_headers,
    )

    # 4. Query Audit Logs as Administrator
    audit_res = await async_client.get("/api/v1/admin/audit-logs", headers=adm_headers)
    assert audit_res.status_code == 200
    audit_data = audit_res.json()["data"]
    items = audit_data["items"]
    assert len(items) >= 3

    # 5. Verify Zero Leakage of Sensitive Parameters in Audit Changes JSON
    sensitive_keys = {"password", "hashed_password", "access_token", "refresh_token", "embedding", "vector"}
    for item in items:
        changes = item.get("changes") or {}
        changes_str = str(changes).lower()
        for key in sensitive_keys:
            assert f"'{key}'" not in changes_str, f"Sensitive key {key} leaked in audit record {item['id']}"

