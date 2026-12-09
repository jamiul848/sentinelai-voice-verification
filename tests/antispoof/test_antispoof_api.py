"""API tests for POST /api/v1/antispoof/check and GET /api/v1/antispoof/health."""

import io
import math
from pathlib import Path
from typing import AsyncGenerator
import uuid

import numpy as np
import pytest
import pytest_asyncio
import soundfile as sf
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from sentinelai.antispoof.api import get_antispoof_service
from sentinelai.antispoof.exceptions import AntiSpoofInferenceError, AntiSpoofTimeoutError
from sentinelai.antispoof.model_loader import (
    DEFAULT_CHECKPOINT_PATH,
    LCNNModelLoader,
)
from sentinelai.antispoof.service import AntiSpoofInferenceService
from sentinelai.auth.jwt_handler import create_access_token
from sentinelai.auth.password import hash_password
from sentinelai.database.connection import get_db_session
from sentinelai.database.models import Base
from sentinelai.database.repositories.user_repository import UserRepository
from sentinelai.main import app


def _wav_bytes(duration_sec: float = 2.0, sample_rate: int = 16000) -> bytes:
    n = int(duration_sec * sample_rate)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    sig = (0.25 * np.sin(2.0 * np.pi * 330.0 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, sig, sample_rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _flac_bytes(duration_sec: float = 2.0, sample_rate: int = 16000) -> bytes:
    n = int(duration_sec * sample_rate)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    sig = (0.25 * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, sig, sample_rate, format="FLAC")
    return buf.getvalue()


@pytest_asyncio.fixture(scope="function")
async def antispoof_db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def antispoof_auth_headers(antispoof_db_session: AsyncSession) -> dict:
    repo = UserRepository(antispoof_db_session)
    user_role = await repo.get_role_by_name("USER")
    if not user_role:
        user_role = await repo.create_role(name="USER", description="Standard User")

    user = await repo.create_user(
        email=f"antispoof_{uuid.uuid4().hex[:8]}@sentinel.local",
        hashed_password=hash_password("StrongTestPass!2026"),
        full_name="AntiSpoof Test User",
        is_active=True,
        is_verified=True,
    )
    await repo.assign_role(user.id, user_role.id)
    await antispoof_db_session.commit()
    token = create_access_token(user_id=user.id, email=user.email, roles=["USER"])
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture(scope="function")
async def api_client(antispoof_db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_db():
        yield antispoof_db_session

    app.dependency_overrides[get_db_session] = override_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_antispoof_health_endpoint(api_client: AsyncClient) -> None:
    res = await api_client.get("/api/v1/antispoof/health")
    assert res.status_code == 200
    body = res.json()
    assert body["replay_detection_supported"] is False
    assert body["trained_scope"] == "preliminary_asvspoof2019_la_balanced_subset"
    assert "checkpoint_exists" in body
    assert "normalization_exists" in body


@pytest.mark.asyncio
async def test_antispoof_check_requires_authentication(api_client: AsyncClient) -> None:
    res = await api_client.post(
        "/api/v1/antispoof/check",
        files={"file": ("probe.wav", _wav_bytes(), "audio/wav")},
    )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_antispoof_check_success_without_voice_profile(
    api_client: AsyncClient,
    antispoof_auth_headers: dict,
) -> None:
    """Verify endpoint works using real checkpoint without requiring any enrolled speaker profile."""
    if not DEFAULT_CHECKPOINT_PATH.exists():
        pytest.skip("Local LCNN checkpoint not present.")

    res = await api_client.post(
        "/api/v1/antispoof/check",
        headers=antispoof_auth_headers,
        files={"file": ("probe.wav", _wav_bytes(duration_sec=2.5), "audio/wav")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["predicted_class"] in (0, 1)
    assert data["prediction"] in ("bonafide", "spoof")
    assert math.isclose(data["bonafide_score"] + data["spoof_score"], 1.0, rel_tol=1e-4, abs_tol=1e-4)
    assert data["input_shape"] == [1, 1, 60, 800]
    assert data["replay_detection_supported"] is False
    assert "preliminary" in data["model_identifier"]
    assert data["processing_time_ms"] >= 0.0

    # Also verify FLAC upload succeeds identically
    flac_res = await api_client.post(
        "/api/v1/antispoof/check",
        headers=antispoof_auth_headers,
        files={"file": ("probe.flac", _flac_bytes(duration_sec=2.5), "audio/flac")},
    )
    assert flac_res.status_code == 200
    flac_data = flac_res.json()
    assert flac_data["input_shape"] == [1, 1, 60, 800]
    assert math.isclose(flac_data["bonafide_score"] + flac_data["spoof_score"], 1.0, rel_tol=1e-4, abs_tol=1e-4)


@pytest.mark.asyncio
async def test_antispoof_check_error_handling(
    api_client: AsyncClient,
    antispoof_auth_headers: dict,
    tmp_path: Path,
) -> None:
    # 1. Empty upload -> 400
    empty_res = await api_client.post(
        "/api/v1/antispoof/check",
        headers=antispoof_auth_headers,
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert empty_res.status_code == 400

    # 2. Invalid container header -> 400
    bad_res = await api_client.post(
        "/api/v1/antispoof/check",
        headers=antispoof_auth_headers,
        files={"file": ("bad.mp3", b"ID3FAKEPAYLOADDATA", "audio/mpeg")},
    )
    assert bad_res.status_code == 400

    # 3. Missing checkpoint -> 503 Service Unavailable (sanitized, no path exposure)
    missing_loader = LCNNModelLoader(
        checkpoint_path=tmp_path / "missing.pth",
        normalization_path=tmp_path / "missing.npz",
    )
    app.dependency_overrides[get_antispoof_service] = lambda: AntiSpoofInferenceService(
        loader=missing_loader
    )
    try:
        missing_res = await api_client.post(
            "/api/v1/antispoof/check",
            headers=antispoof_auth_headers,
            files={"file": ("probe.wav", _wav_bytes(), "audio/wav")},
        )
        assert missing_res.status_code == 503
        detail = missing_res.json()["detail"]
        assert "missing.pth" not in detail
        assert "models/antispoof" not in detail
    finally:
        app.dependency_overrides.pop(get_antispoof_service, None)


@pytest.mark.asyncio
async def test_antispoof_check_oversized_413_timeout_504_and_sanitized_500(
    api_client: AsyncClient,
    antispoof_auth_headers: dict,
) -> None:
    # 1. Payload > 10 MB default upload limit -> HTTP 413
    oversized_payload = b"RIFF" + b"\x00" * (10 * 1024 * 1024 + 1024)
    res_413 = await api_client.post(
        "/api/v1/antispoof/check",
        headers=antispoof_auth_headers,
        files={"file": ("oversized.wav", oversized_payload, "audio/wav")},
    )
    assert res_413.status_code == 413

    # 2. Internal inference error -> HTTP 500 with sanitized generic message
    class _FailingInferenceService(AntiSpoofInferenceService):
        async def check_audio(self, audio_file):
            raise AntiSpoofInferenceError("SECRET_INTERNAL_TRACEBACK_PATH:/var/private/weights.pth")

    app.dependency_overrides[get_antispoof_service] = lambda: _FailingInferenceService()
    try:
        res_500 = await api_client.post(
            "/api/v1/antispoof/check",
            headers=antispoof_auth_headers,
            files={"file": ("probe.wav", _wav_bytes(), "audio/wav")},
        )
        assert res_500.status_code == 500
        body_500 = res_500.json()["detail"]
        assert "SECRET_INTERNAL_TRACEBACK_PATH" not in body_500
        assert "weights.pth" not in body_500
    finally:
        app.dependency_overrides.pop(get_antispoof_service, None)

    # 3. Inference timeout -> HTTP 504 with sanitized message
    class _TimeoutService(AntiSpoofInferenceService):
        async def check_audio(self, audio_file):
            raise AntiSpoofTimeoutError("Internal worker thread exceeded 30.0s")

    app.dependency_overrides[get_antispoof_service] = lambda: _TimeoutService()
    try:
        res_504 = await api_client.post(
            "/api/v1/antispoof/check",
            headers=antispoof_auth_headers,
            files={"file": ("probe.wav", _wav_bytes(), "audio/wav")},
        )
        assert res_504.status_code == 504
        assert "timed out" in res_504.json()["detail"].lower()
    finally:
        app.dependency_overrides.pop(get_antispoof_service, None)
