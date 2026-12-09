"""End-to-End Voice Biometric Lifecycle Integration Tests.

Validates:
Consent Verification -> Enrollment -> Active Profile Inspection ->
1:1 Verification -> History Persistence -> Re-Enrollment ->
Profile Revocation & Vector Shredding -> Verification Blockage Post-Revocation.
"""

import pytest
from httpx import AsyncClient
from tests.e2e.conftest import create_synthetic_wav_bytes


@pytest.mark.asyncio
async def test_end_to_end_biometric_lifecycle(
    async_client: AsyncClient,
    seeded_threshold,
):
    email = "bio_lifecycle@sentinelvoice.io"
    password = "BiometricPass!123"

    # 1. Register & Authenticate User
    reg_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Biometric Lifecycle User",
            "email": email,
            "password": password,
            "password_confirm": password,
            "accept_privacy_terms": True,
        },
    )
    assert reg_res.status_code == 201

    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Check Initial Consent Status (Must be empty/unconsented)
    consent_check = await async_client.get("/api/v1/consent/me", headers=headers)
    assert consent_check.status_code in (200, 404)
    if consent_check.status_code == 200:
        c_body = consent_check.json()
        c_data = c_body.get("data", c_body)
        assert c_data.get("has_active_consent") is False

    # 3. Attempt Enrollment without Consent (Must Fail)
    enroll_files = [
        ("files", ("s1.wav", create_synthetic_wav_bytes(duration_sec=2.0), "audio/wav")),
        ("files", ("s2.wav", create_synthetic_wav_bytes(duration_sec=2.1), "audio/wav")),
        ("files", ("s3.wav", create_synthetic_wav_bytes(duration_sec=2.2), "audio/wav")),
    ]
    unauthorized_enroll = await async_client.post(
        "/api/v1/biometrics/enroll",
        headers=headers,
        files=enroll_files,
    )
    assert unauthorized_enroll.status_code == 403

    # 4. Grant Legal Biometric Consent
    consent_res = await async_client.post(
        "/api/v1/consent",
        headers=headers,
        json={
            "consent_type": "VOICE_BIOMETRIC_ENROLLMENT",
            "consent_version": "1.0",
        },
    )
    assert consent_res.status_code == 201

    # Verify Consent State is Active
    consent_status = await async_client.get("/api/v1/consent/me", headers=headers)
    assert consent_status.status_code == 200
    c_status_body = consent_status.json()
    c_status_data = c_status_body.get("data", c_status_body)
    assert c_status_data["has_active_consent"] is True

    # 5. Execute Multi-Sample Voice Enrollment (3 recordings)
    enroll_res = await async_client.post(
        "/api/v1/biometrics/enroll",
        headers=headers,
        files=enroll_files,
    )
    assert enroll_res.status_code == 201
    enroll_data = enroll_res.json()
    assert enroll_data["status"] == "ACTIVE"
    assert enroll_data["sample_count"] == 3
    profile_id = enroll_data["profile_id"]

    # 6. Retrieve Active Profile Metadata (Zero Vector Leakage)
    profile_res = await async_client.get("/api/v1/biometrics/profile", headers=headers)
    assert profile_res.status_code == 200
    profile_body = profile_res.json()
    profile_data = profile_body.get("data", profile_body)
    assert profile_data["id"] == profile_id
    assert profile_data["status"] == "ACTIVE"
    assert profile_data["sample_count"] == 3
    assert "embedding" not in profile_data
    assert "vector" not in profile_data
    assert "embedding_path" not in profile_data

    # 7. Execute 1:1 Voice Verification Probe
    probe_files = {
        "file": ("probe.wav", create_synthetic_wav_bytes(duration_sec=2.0), "audio/wav"),
    }
    verify_res = await async_client.post(
        "/api/v1/biometrics/verify",
        headers=headers,
        files=probe_files,
    )
    assert verify_res.status_code == 200
    verify_body = verify_res.json()
    verify_data = verify_body.get("data", verify_body)
    assert "decision" in verify_data
    assert verify_data["decision"] in ("MATCH", "NO_MATCH")
    assert "similarity_score" in verify_data
    assert "applied_threshold" in verify_data
    assert verify_data["processing_time_ms"] > 0

    # 8. Retrieve Verification Event History
    history_res = await async_client.get(
        "/api/v1/biometrics/verification-history",
        headers=headers,
    )
    assert history_res.status_code == 200
    history_body = history_res.json()
    history_data = history_body.get("data", history_body)
    assert history_data["total"] >= 1
    assert history_data["items"][0]["decision"] == verify_data["decision"]

    # 9. Re-Enroll Voiceprint (New Centroid Replaces Prior Active Profile)
    re_enroll_files = [
        ("files", ("s1_new.wav", create_synthetic_wav_bytes(duration_sec=2.3), "audio/wav")),
        ("files", ("s2_new.wav", create_synthetic_wav_bytes(duration_sec=2.4), "audio/wav")),
        ("files", ("s3_new.wav", create_synthetic_wav_bytes(duration_sec=2.5), "audio/wav")),
    ]
    re_enroll_res = await async_client.post(
        "/api/v1/biometrics/profile/re-enroll",
        headers=headers,
        files=re_enroll_files,
    )
    assert re_enroll_res.status_code == 201
    re_enroll_body = re_enroll_res.json()
    re_enroll_data = re_enroll_body.get("data", re_enroll_body)
    new_profile_id = re_enroll_data["profile_id"]
    assert new_profile_id != profile_id

    # 10. Verify Profile History (Both Profiles Documented)
    history_profiles = await async_client.get(
        "/api/v1/biometrics/profile/history",
        headers=headers,
    )
    assert history_profiles.status_code == 200
    p_body = history_profiles.json()
    profiles = p_body if isinstance(p_body, list) else p_body.get("data", p_body)
    assert len(profiles) >= 2

    # 11. Revoke Voice Profile (NIST SP 800-88 Cryptographic Shredding)
    revoke_res = await async_client.delete(
        "/api/v1/biometrics/profile",
        headers=headers,
    )
    assert revoke_res.status_code == 200
    rev_body = revoke_res.json()
    rev_data = rev_body.get("data", rev_body)
    assert rev_data["status"] == "REVOKED"

    # 12. Confirm Subsequent Verification Probe is Rejected
    post_revoke_verify = await async_client.post(
        "/api/v1/biometrics/verify",
        headers=headers,
        files=probe_files,
    )
    assert post_revoke_verify.status_code in (400, 404)
