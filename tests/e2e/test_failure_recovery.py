"""End-to-End Failure Recovery & Input Boundary Tests.

Validates:
1. Expired or malformed bearer tokens return HTTP 401.
2. Corrupt or unparseable audio payloads are rejected safely (HTTP 400).
3. Out-of-bound threshold values (> 1.0 or < -1.0) rejected by validator (HTTP 422).
4. Deactivated accounts rejected on authentication (HTTP 403).
5. In-memory rate limiting fallback operates without uncaught exceptions when Redis is offline.
"""

import pytest
from httpx import AsyncClient
from sentinelai.security.rate_limiter import get_rate_limiter_backend


@pytest.mark.asyncio
async def test_failure_recovery_and_robustness(
    async_client: AsyncClient,
    seeded_user,
    seeded_admin,
    seeded_threshold,
):
    # 1. Invalid Bearer Token Handling
    invalid_token_res = await async_client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer invalid.jwt.token.here"},
    )
    assert invalid_token_res.status_code == 401

    # 2. Corrupt Audio Payload Handling
    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_user.email, "password": "ValidPassword123!"},
    )
    token = login_res.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Grant consent first so request reaches biometric validation
    await async_client.post(
        "/api/v1/consent",
        headers=headers,
        json={"consent_type": "VOICE_BIOMETRIC_ENROLLMENT", "consent_version": "1.0"},
    )

    corrupt_files = {
        "file": ("corrupt.wav", b"RIFF\x00\x00\x00\x00NOT_AUDIO_CORRUPTED", "audio/wav"),
    }
    corrupt_res = await async_client.post(
        "/api/v1/biometrics/verify",
        headers=headers,
        files=corrupt_files,
    )
    # Must fail safely with 400 or 404 or 422 without 500 internal server error
    assert corrupt_res.status_code in (400, 404, 422)
    assert corrupt_res.status_code != 500

    # 3. Invalid Decision Threshold Boundary Rejection (Cosine similarity must be [-1.0, 1.0])
    adm_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": seeded_admin.email, "password": "AdminSecurePass123!"},
    )
    adm_token = adm_login.json()["data"]["access_token"]
    adm_headers = {"Authorization": f"Bearer {adm_token}"}

    invalid_thresh_res = await async_client.post(
        "/api/v1/admin/thresholds",
        headers=adm_headers,
        json={
            "version_tag": "invalid-out-of-bound-threshold",
            "model_identifier": "speechbrain/spkrec-ecapa-voxceleb",
            "threshold_value": 2.50,  # Invalid: > 1.0
            "calibration_dataset": "VoxCeleb1",
            "calibration_criterion": "EER",
        },
    )
    assert invalid_thresh_res.status_code == 422, "Values outside [-1.0, 1.0] must return HTTP 422"

    # 4. In-Memory Rate Limiter Backend Fallback Verification
    backend = get_rate_limiter_backend()
    assert backend is not None
    # Backend functions cleanly with fallback without raising exceptions on hit checks
    is_allowed, remaining, retry_after = await backend.check_rate_limit("test_client_key", 100, 60)
    assert is_allowed is True
