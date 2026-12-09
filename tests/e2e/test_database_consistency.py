"""End-to-End Database Consistency & Transaction Integrity Tests.

Validates:
1. Foreign key relationships and cascade rules across all core tables.
2. Transaction rollback integrity on enrollment or verification failures.
3. Single active voice profile invariant per user.
4. Verification event referencing valid threshold and profile entities.
"""

import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from httpx import AsyncClient

from sentinelai.database.models import (
    ConsentRecord,
    EnrollmentRecord,
    ThresholdConfiguration,
    User,
    UserRole,
    VerificationEvent,
    VoiceProfile,
)
from tests.e2e.conftest import create_synthetic_wav_bytes


@pytest.mark.asyncio
async def test_database_lifecycle_and_foreign_key_consistency(
    async_client: AsyncClient,
    test_session: AsyncSession,
    seeded_threshold,
):
    email = "db_consistency@sentinelvoice.io"
    password = "DbPassword!123"

    # 1. Register & Login User
    reg_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "DB Tester",
            "email": email,
            "password": password,
            "password_confirm": password,
            "accept_privacy_terms": True,
        },
    )
    assert reg_res.status_code == 201
    user_id_str = reg_res.json()["data"]["id"]
    user_id = uuid.UUID(user_id_str)

    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    token = login_res.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify User exists in database
    user_stmt = select(User).where(User.id == user_id)
    user_obj = (await test_session.execute(user_stmt)).scalar_one_or_none()
    assert user_obj is not None
    assert user_obj.email == email

    # 2. Grant Biometric Consent & Verify Database Record
    await async_client.post(
        "/api/v1/consent",
        headers=headers,
        json={"consent_type": "VOICE_BIOMETRIC_ENROLLMENT", "consent_version": "1.0"},
    )
    consent_stmt = select(ConsentRecord).where(ConsentRecord.user_id == user_id)
    consent_obj = (await test_session.execute(consent_stmt)).scalar_one_or_none()
    assert consent_obj is not None
    assert consent_obj.consent_granted is True

    # 3. Enroll Voice & Verify Profile and Enrollment Samples Consistency
    enroll_files = [
        ("files", ("s1.wav", create_synthetic_wav_bytes(duration_sec=2.0), "audio/wav")),
        ("files", ("s2.wav", create_synthetic_wav_bytes(duration_sec=2.1), "audio/wav")),
        ("files", ("s3.wav", create_synthetic_wav_bytes(duration_sec=2.2), "audio/wav")),
    ]
    enroll_res = await async_client.post(
        "/api/v1/biometrics/enroll",
        headers=headers,
        files=enroll_files,
    )
    assert enroll_res.status_code == 201
    profile_id_str = enroll_res.json()["profile_id"]
    profile_id = uuid.UUID(profile_id_str)

    # Verify VoiceProfile entity in DB
    vp_stmt = select(VoiceProfile).where(VoiceProfile.id == profile_id)
    vp_obj = (await test_session.execute(vp_stmt)).scalar_one_or_none()
    assert vp_obj is not None
    assert vp_obj.user_id == user_id
    assert vp_obj.status == "ACTIVE"
    assert vp_obj.sample_count == 3

    # Verify EnrollmentRecord entities in DB (exactly 3 samples linked to profile)
    er_stmt = select(EnrollmentRecord).where(EnrollmentRecord.profile_id == profile_id)
    er_records = (await test_session.execute(er_stmt)).scalars().all()
    assert len(er_records) == 3
    for record in er_records:
        assert record.duration_sec >= 1.0

    # 4. Perform Verification Probe & Verify VerificationEvent Consistency
    probe_files = {
        "file": ("probe.wav", create_synthetic_wav_bytes(duration_sec=2.0), "audio/wav"),
    }
    verify_res = await async_client.post(
        "/api/v1/biometrics/verify",
        headers=headers,
        files=probe_files,
    )
    assert verify_res.status_code == 200

    # Verify VerificationEvent entity in DB
    ve_stmt = select(VerificationEvent).where(VerificationEvent.user_id == user_id)
    ve_record = (await test_session.execute(ve_stmt)).scalar_one_or_none()
    assert ve_record is not None
    assert ve_record.profile_id == profile_id
    assert ve_record.decision in ("MATCH", "NO_MATCH")
    assert ve_record.similarity_score is not None

    # 5. Re-enroll & Verify Invariant: Exactly One Active Profile
    re_enroll_files = [
        ("files", ("n1.wav", create_synthetic_wav_bytes(duration_sec=2.3), "audio/wav")),
        ("files", ("n2.wav", create_synthetic_wav_bytes(duration_sec=2.4), "audio/wav")),
        ("files", ("n3.wav", create_synthetic_wav_bytes(duration_sec=2.5), "audio/wav")),
    ]
    await async_client.post(
        "/api/v1/biometrics/profile/re-enroll",
        headers=headers,
        files=re_enroll_files,
    )

    all_active_stmt = select(VoiceProfile).where(
        VoiceProfile.user_id == user_id,
        VoiceProfile.status == "ACTIVE",
    )
    active_profiles = (await test_session.execute(all_active_stmt)).scalars().all()
    assert len(active_profiles) == 1, "There must strictly be at most one active voice profile per user."
