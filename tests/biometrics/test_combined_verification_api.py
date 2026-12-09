"""API, service, and database audit tests for POST /api/v1/biometrics/verify-combined."""

import asyncio
import io
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

from httpx import AsyncClient
import numpy as np
import pytest
import soundfile as sf
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from sentinelai.antispoof.exceptions import AntiSpoofModelNotFoundError, AntiSpoofTimeoutError
from sentinelai.antispoof.schemas import AntiSpoofCheckResponse
from sentinelai.auth.jwt_handler import create_access_token
from sentinelai.biometrics.combined_verification_service import CombinedVerificationService
from sentinelai.biometrics.exceptions import AuditPersistenceError
from sentinelai.database.models.verification_event import VerificationEvent
from sentinelai.database.repositories.verification_repository import VerificationRepository
from tests.biometrics.conftest import create_synthetic_wav_bytes


def _flac_bytes(duration_sec: float = 2.0, sample_rate: int = 16000) -> bytes:
    n = int(duration_sec * sample_rate)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    sig = (0.3 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, sig, sample_rate, format="FLAC")
    return buf.getvalue()


def _antispoof_result(is_spoof: bool = False) -> AntiSpoofCheckResponse:
    return AntiSpoofCheckResponse(
        prediction="spoof" if is_spoof else "bonafide",
        predicted_class=1 if is_spoof else 0,
        is_spoof=is_spoof,
        bonafide_score=0.08 if is_spoof else 0.94,
        spoof_score=0.92 if is_spoof else 0.06,
        processing_time_ms=42.5,
        audio_duration_sec=2.0,
        input_shape=[1, 1, 60, 800],
        model_identifier="lcnn-lfcc-asvspoof2019-la-preliminary",
    )


async def _enroll_user(async_client: AsyncClient, auth_headers: dict) -> str:
    files = [
        ("files", (f"enroll_{i}.wav", create_synthetic_wav_bytes(duration_sec=2.0, freq_hz=440.0), "audio/wav"))
        for i in range(3)
    ]
    res = await async_client.post("/api/v1/biometrics/enroll", headers=auth_headers, files=files)
    assert res.status_code == 201
    return res.json()["profile_id"]


@pytest.mark.asyncio
async def test_verify_combined_requires_auth_consent_and_enrollment(
    async_client: AsyncClient,
    seeded_user,
    consented_user,
    auth_headers: dict,
):
    wav = create_synthetic_wav_bytes()

    # 1. Unauthenticated -> 401
    r_unauth = await async_client.post(
        "/api/v1/biometrics/verify-combined",
        files={"file": ("probe.wav", wav, "audio/wav")},
    )
    assert r_unauth.status_code == 401

    # 2. Missing consent -> 403
    from sentinelai.database.repositories.user_repository import UserRepository
    # Use fresh user without consent by revoking or testing non-consented token
    # Note: seeded_user is consented_user's underlying row in test_biometrics conftest,
    # so test missing enrollment first with consented auth_headers:
    r_no_prof = await async_client.post(
        "/api/v1/biometrics/verify-combined",
        headers=auth_headers,
        files={"file": ("probe.wav", wav, "audio/wav")},
    )
    assert r_no_prof.status_code == 404
    assert r_no_prof.json()["error_code"] == "PROFILE_NOT_FOUND"


@pytest.mark.asyncio
async def test_verify_combined_consent_enforced(
    async_client: AsyncClient,
    seeded_user,
):
    token = create_access_token(user_id=seeded_user.id, email=seeded_user.email, roles=["USER"])
    headers = {"Authorization": f"Bearer {token}"}
    res = await async_client.post(
        "/api/v1/biometrics/verify-combined",
        headers=headers,
        files={"file": ("probe.wav", create_synthetic_wav_bytes(), "audio/wav")},
    )
    assert res.status_code == 403
    assert res.json()["error_code"] == "BIOMETRIC_CONSENT_REQUIRED"


@pytest.mark.asyncio
async def test_verify_combined_accept_match_plus_bonafide_wav_and_flac_and_audit(
    async_client: AsyncClient,
    auth_headers: dict,
    seeded_threshold,
    test_session: AsyncSession,
    consented_user,
):
    await _enroll_user(async_client, auth_headers)
    probe_wav = create_synthetic_wav_bytes(duration_sec=2.0, freq_hz=440.0)

    with patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        return_value=_antispoof_result(is_spoof=False),
    ) as mock_lcnn:
        res_wav = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("probe.wav", probe_wav, "audio/wav")},
        )
        assert res_wav.status_code == 200
        body = res_wav.json()
        assert body["final_decision"] == "ACCEPT"
        assert body["authenticated"] is True
        assert body["reason"] == "ALL_CHECKS_PASSED"
        assert body["speaker_decision"] == "MATCH"
        assert body["antispoof_decision"] == "BONAFIDE"
        assert body["bonafide_score"] == pytest.approx(0.94)
        assert body["spoof_score"] == pytest.approx(0.06)
        assert body["experimental"] is True
        assert body["replay_detection_supported"] is False
        assert body["audit_recorded"] is True
        assert mock_lcnn.call_count == 1
        assert isinstance(mock_lcnn.call_args.args[0], bytes)

        # Also test valid FLAC upload
        res_flac = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("probe.flac", _flac_bytes(), "audio/flac")},
        )
        assert res_flac.status_code == 200
        assert res_flac.json()["audit_recorded"] is True

    # Confirm VerificationEvent persisted cleanly with combined fields
    repo = VerificationRepository(test_session)
    events = await repo.get_user_verification_history(user_id=consented_user.id)
    assert len(events) == 2
    combined_ev = events[0]
    assert combined_ev.verification_mode == "combined"
    assert combined_ev.final_decision in ("ACCEPT", "REJECT")


@pytest.mark.asyncio
async def test_verify_combined_reject_outcomes_and_persisted_audit(
    async_client: AsyncClient,
    auth_headers: dict,
    seeded_threshold,
    test_session: AsyncSession,
    consented_user,
):
    await _enroll_user(async_client, auth_headers)
    matching_wav = create_synthetic_wav_bytes(duration_sec=2.0, freq_hz=440.0)
    mismatch_wav = create_synthetic_wav_bytes(duration_sec=2.0, freq_hz=880.0)

    # 1. Match + Spoof -> REJECT (SPOOF_DETECTED)
    with patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        return_value=_antispoof_result(is_spoof=True),
    ):
        r_spoof = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("spoof.wav", matching_wav, "audio/wav")},
        )
    assert r_spoof.status_code == 200
    d_spoof = r_spoof.json()
    assert d_spoof["final_decision"] == "REJECT"
    assert d_spoof["authenticated"] is False
    assert d_spoof["speaker_decision"] == "MATCH"
    assert d_spoof["antispoof_decision"] == "SPOOF"
    assert d_spoof["reason"] == "SPOOF_DETECTED"

    # 2. No Match + Bona fide -> REJECT (SPEAKER_MISMATCH)
    with patch(
        "sentinelai.biometrics.combined_verification_service.compute_cosine_similarity",
        return_value=0.10,
    ), patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        return_value=_antispoof_result(is_spoof=False),
    ):
        r_mismatch = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("mismatch.wav", mismatch_wav, "audio/wav")},
        )
    assert r_mismatch.status_code == 200
    d_mismatch = r_mismatch.json()
    assert d_mismatch["final_decision"] == "REJECT"
    assert d_mismatch["authenticated"] is False
    assert d_mismatch["speaker_decision"] == "NO_MATCH"
    assert d_mismatch["antispoof_decision"] == "BONAFIDE"
    assert d_mismatch["reason"] == "SPEAKER_MISMATCH"

    # 3. No Match + Spoof -> REJECT (BOTH_CHECKS_FAILED)
    with patch(
        "sentinelai.biometrics.combined_verification_service.compute_cosine_similarity",
        return_value=0.10,
    ), patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        return_value=_antispoof_result(is_spoof=True),
    ):
        r_both = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("both.wav", mismatch_wav, "audio/wav")},
        )
    assert r_both.status_code == 200
    assert r_both.json()["reason"] == "BOTH_CHECKS_FAILED"

    # Confirm all 3 rejections persisted cleanly
    repo = VerificationRepository(test_session)
    events = await repo.get_user_verification_history(user_id=consented_user.id)
    assert len(events) == 3
    reasons = {ev.rejection_reason for ev in events}
    assert reasons == {"SPOOF_DETECTED", "SPEAKER_MISMATCH", "BOTH_CHECKS_FAILED"}
    # Crucially: spoof rejection must NOT mark `decision == "MATCH"` in analytics
    assert all(ev.decision == "NO_MATCH" for ev in events)


@pytest.mark.asyncio
async def test_verify_combined_fails_closed_on_model_unavailable_timeout_and_invalid_audio(
    async_client: AsyncClient,
    auth_headers: dict,
    seeded_threshold,
    test_session: AsyncSession,
    consented_user,
):
    await _enroll_user(async_client, auth_headers)
    wav = create_synthetic_wav_bytes()

    # 1. Invalid audio -> 400
    r_bad = await async_client.post(
        "/api/v1/biometrics/verify-combined",
        headers=auth_headers,
        files={"file": ("bad.mp3", b"NOT_WAV_OR_FLAC", "audio/mpeg")},
    )
    assert r_bad.status_code == 400

    # 2. Oversized upload -> 413
    oversized = b"RIFF" + b"\x00" * (10 * 1024 * 1024 + 512)
    r_big = await async_client.post(
        "/api/v1/biometrics/verify-combined",
        headers=auth_headers,
        files={"file": ("big.wav", oversized, "audio/wav")},
    )
    assert r_big.status_code == 413

    # 3. LCNN unavailable -> REJECT (SERVICE_UNAVAILABLE) + audited
    with patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        side_effect=AntiSpoofModelNotFoundError("secret_path/models/lcnn.pth"),
    ):
        r_unavail = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("probe.wav", wav, "audio/wav")},
        )
    assert r_unavail.status_code == 200
    d_unavail = r_unavail.json()
    assert d_unavail["final_decision"] == "REJECT"
    assert d_unavail["authenticated"] is False
    assert d_unavail["reason"] == "SERVICE_UNAVAILABLE"
    assert d_unavail["antispoof_status"] == "UNAVAILABLE"
    assert "secret_path" not in str(d_unavail)

    # 4. LCNN timeout -> REJECT (SERVICE_UNAVAILABLE)
    with patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        side_effect=AntiSpoofTimeoutError("timed out"),
    ):
        r_to = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("probe.wav", wav, "audio/wav")},
        )
    assert r_to.status_code == 200
    assert r_to.json()["reason"] == "SERVICE_UNAVAILABLE"
    assert r_to.json()["antispoof_status"] == "TIMEOUT"

    # 5. ECAPA timeout -> REJECT (SERVICE_UNAVAILABLE) with nullable similarity_score persisted
    async def _raise_timeout(coro, *args, **kwargs):
        coro.close()
        raise asyncio.TimeoutError()

    with patch(
        "sentinelai.biometrics.combined_verification_service.asyncio.wait_for",
        side_effect=_raise_timeout,
    ), patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        return_value=_antispoof_result(is_spoof=False),
    ):
        r_ecapa_to = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("probe.wav", wav, "audio/wav")},
        )
    assert r_ecapa_to.status_code == 200
    d_ecapa_to = r_ecapa_to.json()
    assert d_ecapa_to["final_decision"] == "REJECT"
    assert d_ecapa_to["reason"] == "SERVICE_UNAVAILABLE"
    assert d_ecapa_to["speaker_status"] == "TIMEOUT"
    assert d_ecapa_to["speaker_similarity_score"] is None

    # Confirm legacy verification history endpoint reads both combined and legacy events cleanly
    hist_res = await async_client.get(
        "/api/v1/biometrics/verification-history",
        headers=auth_headers,
    )
    assert hist_res.status_code == 200
    assert hist_res.json()["total"] == 3


@pytest.mark.asyncio
async def test_verify_combined_fails_closed_when_audit_persistence_fails(
    async_client: AsyncClient,
    auth_headers: dict,
    seeded_threshold,
):
    await _enroll_user(async_client, auth_headers)
    wav = create_synthetic_wav_bytes()

    with patch(
        "sentinelai.biometrics.combined_verification_service.AntiSpoofInferenceService.check_audio",
        new_callable=AsyncMock,
        return_value=_antispoof_result(is_spoof=False),
    ), patch(
        "sentinelai.biometrics.combined_verification_service.VerificationRepository.create_verification_event",
        new_callable=AsyncMock,
        side_effect=SQLAlchemyError("Simulated DB commit failure"),
    ):
        res = await async_client.post(
            "/api/v1/biometrics/verify-combined",
            headers=auth_headers,
            files={"file": ("probe.wav", wav, "audio/wav")},
        )

    assert res.status_code == 503
    assert res.json()["error_code"] == "AUDIT_PERSISTENCE_FAILED"
    assert "Simulated DB" not in res.json()["detail"]


@pytest.mark.asyncio
async def test_legacy_verification_event_remains_readable(
    async_client: AsyncClient,
    auth_headers: dict,
    test_session: AsyncSession,
    consented_user,
):
    """Ensure pre-existing speaker-only VerificationEvent rows deserialize cleanly."""
    legacy_row = VerificationEvent(
        user_id=consented_user.id,
        decision="MATCH",
        similarity_score=0.812345,
        applied_threshold=0.405898,
        is_match=True,
        processing_time_ms=150.0,
    )
    test_session.add(legacy_row)
    await test_session.commit()

    res = await async_client.get("/api/v1/biometrics/verification-history", headers=auth_headers)
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["verification_mode"] == "speaker_only"
    assert items[0]["final_decision"] is None
    assert items[0]["similarity_score"] == pytest.approx(0.812345)
