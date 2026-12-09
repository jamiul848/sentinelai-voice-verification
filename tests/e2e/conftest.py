"""Shared test fixtures for Sentinel Voice Phase 8E End-to-End Suite."""

import io
from pathlib import Path
from typing import AsyncGenerator
import numpy as np
import pytest
import pytest_asyncio
import soundfile as sf
import torch
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from sentinelai.auth.jwt_handler import create_access_token
from sentinelai.auth.password import hash_password
from sentinelai.biometrics.storage import BiometricStorageManager
from sentinelai.config import get_settings
from sentinelai.database.connection import get_db_session
from sentinelai.database.models import Base
from sentinelai.database.models.consent_record import ConsentRecord
from sentinelai.database.models.threshold_configuration import ThresholdConfiguration
from sentinelai.database.models.user import User
from sentinelai.database.repositories.user_repository import UserRepository
from sentinelai.main import app
from sentinelai.speaker.config import SpeakerConfig
from sentinelai.speaker.model import ECAPAModelLoader


class FastBiometricMockModel:
    """Mock model producing deterministic embeddings with distinct seeds for distinct audio."""

    def __init__(self, embedding_dim: int = 192) -> None:
        self.embedding_dim = embedding_dim
        self.eval_called = False

    def eval(self) -> "FastBiometricMockModel":
        self.eval_called = True
        return self

    def encode_batch(self, wavs: torch.Tensor, wav_lens: torch.Tensor = None) -> torch.Tensor:
        batch_size = wavs.shape[0] if wavs.ndim >= 2 else 1
        weights = torch.arange(1, wavs.shape[-1] + 1, device=wavs.device, dtype=torch.float32)
        val = float(torch.sum(wavs[0] * weights).item())
        data_hash = (int(abs(val) * 1000) % 99999) + 1
        generator = torch.Generator().manual_seed(data_hash)
        raw_emb = torch.randn((batch_size, 1, self.embedding_dim), generator=generator, dtype=torch.float32)
        return raw_emb


def create_synthetic_wav_bytes(
    sample_rate: int = 16000,
    duration_sec: float = 2.0,
    freq_hz: float = 440.0,
) -> bytes:
    """Generate a deterministic in-memory WAV byte stream."""
    num_samples = int(sample_rate * duration_sec)
    t = np.linspace(0.0, duration_sec, num_samples, endpoint=False)
    signal = (0.5 * np.sin(2.0 * np.pi * freq_hz * t)).astype(np.float32)

    buf = io.BytesIO()
    sf.write(buf, signal, sample_rate, format="WAV", subtype="PCM_16")
    buf.seek(0)
    return buf.read()


@pytest_asyncio.fixture(scope="function")
async def test_db_engine():
    """Create an isolated in-memory SQLite async database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        future=True,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def test_session(test_db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Yield a transactional AsyncSession bound to the in-memory engine."""
    session_factory = async_sessionmaker(
        bind=test_db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def async_client(test_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create an AsyncClient with the database session dependency overridden."""
    async def _override_get_db_session():
        yield test_session

    app.dependency_overrides[get_db_session] = _override_get_db_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def configure_test_environment(monkeypatch, tmp_path: Path):
    """Automatically configure mock model and storage for fast, isolated tests."""
    store_dir = tmp_path / "biometric_test_store"
    store_dir.mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    monkeypatch.setattr(settings, "biometric_store_path", store_dir)
    monkeypatch.setattr(
        settings,
        "biometric_encryption_key",
        "bXlfdGVzdF9tYXN0ZXJfa2V5XzMyYnl0ZXNfbG9uZw==",
    )

    mock_model = FastBiometricMockModel(embedding_dim=192)
    config = SpeakerConfig(device="cpu", normalize_embeddings=True)
    loader = ECAPAModelLoader(config=config)
    loader._model = mock_model
    loader._is_loaded = True

    monkeypatch.setattr("sentinelai.speaker.model.get_model_loader", lambda *a, **kw: loader)
    monkeypatch.setattr("sentinelai.speaker.embedding.get_model_loader", lambda *a, **kw: loader)
    yield


@pytest_asyncio.fixture(scope="function")
async def seeded_threshold(test_session: AsyncSession) -> ThresholdConfiguration:
    """Seed the Phase 5E calibrated baseline threshold configuration."""
    threshold = ThresholdConfiguration(
        version_tag="librispeech-dev-clean-eer-v1.0",
        model_identifier="speechbrain/spkrec-ecapa-voxceleb",
        threshold_value=0.405898,
        calibration_dataset="LibriSpeech dev-clean",
        calibration_criterion="EER",
        calibration_metadata={"eer": 0.052, "trials": 1200},
        is_active=True,
    )
    test_session.add(threshold)
    await test_session.commit()
    await test_session.refresh(threshold)
    return threshold


@pytest_asyncio.fixture(scope="function")
async def seeded_user(test_session: AsyncSession) -> User:
    """Seed a standard active USER with USER role."""
    repo = UserRepository(test_session)
    user_role = await repo.get_role_by_name("USER")
    if not user_role:
        user_role = await repo.create_role(name="USER", description="Standard User")

    pw_hash = hash_password("ValidPassword123!")
    user = await repo.create_user(
        email="operator_user@sentinelvoice.io",
        hashed_password=pw_hash,
        full_name="Standard User",
        is_active=True,
        is_verified=True,
    )
    await repo.assign_role(user.id, user_role.id)
    await test_session.commit()
    return await repo.get_by_id(user.id)


@pytest_asyncio.fixture(scope="function")
async def seeded_admin(test_session: AsyncSession) -> User:
    """Seed an administrator account with ADMIN role."""
    repo = UserRepository(test_session)
    admin_role = await repo.get_role_by_name("ADMIN")
    if not admin_role:
        admin_role = await repo.create_role(name="ADMIN", description="Administrator")

    pw_hash = hash_password("AdminSecurePass123!")
    admin = await repo.create_user(
        email="operator_admin@sentinelvoice.io",
        hashed_password=pw_hash,
        full_name="Fleet Administrator",
        is_active=True,
        is_verified=True,
    )
    await repo.assign_role(admin.id, admin_role.id)
    await test_session.commit()
    return await repo.get_by_id(admin.id)
