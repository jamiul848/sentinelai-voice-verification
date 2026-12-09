"""Unit tests for LCNN architecture, checkpoint loading, LFCC extraction, and inference."""

import io
import math
from pathlib import Path
import numpy as np
import pytest
import soundfile as sf
import torch

from sentinelai.antispoof.exceptions import (
    AntiSpoofAudioError,
    AntiSpoofModelNotFoundError,
    AntiSpoofPayloadTooLargeError,
    AntiSpoofTimeoutError,
)
from sentinelai.antispoof.features import (
    DEFAULT_NORMALIZATION_PATH,
    LCNNFeatureExtractor,
    LFCCFeatureConfig,
    load_normalization_stats,
)
from sentinelai.antispoof.model_arch import (
    LCNN_EXPECTED_INPUT_SHAPE,
    LCNN_EXPECTED_PARAMETER_COUNT,
    LCNNSmall,
    count_trainable_parameters,
)
from sentinelai.antispoof.model_loader import (
    DEFAULT_CHECKPOINT_PATH,
    LCNNModelLoader,
)
from sentinelai.antispoof.service import (
    AntiSpoofInferenceService,
    _get_antispoof_semaphore,
    _reset_antispoof_semaphore,
)


def _make_wav_bytes(
    sample_rate: int = 16000,
    channels: int = 1,
    duration_sec: float = 2.0,
    freq_hz: float = 220.0,
) -> bytes:
    """Create in-memory WAV bytes for feature extraction and inference unit tests."""
    num_samples = int(sample_rate * duration_sec)
    t = np.linspace(0.0, duration_sec, num_samples, endpoint=False)
    wave = (0.2 * np.sin(2.0 * np.pi * freq_hz * t) + 0.05 * np.sin(2.0 * np.pi * freq_hz * 2.0 * t)).astype(
        np.float32
    )
    data = np.column_stack([wave] * channels) if channels > 1 else wave
    buf = io.BytesIO()
    sf.write(buf, data, sample_rate, format="WAV", subtype="PCM_16")
    return buf.getvalue()


class TestLCNNArchitectureAndCheckpoint:
    """Verify exact 122,882-param LCNN architecture and strict checkpoint loading."""

    def test_lcnn_exact_parameter_count_and_dummy_forward(self) -> None:
        model = LCNNSmall(num_classes=2)
        assert count_trainable_parameters(model) == LCNN_EXPECTED_PARAMETER_COUNT
        assert count_trainable_parameters(model) == 122_882

        model.eval()
        dummy = torch.randn(*LCNN_EXPECTED_INPUT_SHAPE)
        with torch.no_grad():
            out = model(dummy)
        assert tuple(out.shape) == (1, 2)
        assert torch.all(torch.isfinite(out))

    def test_real_checkpoint_and_normalization_load_strict(self) -> None:
        if not DEFAULT_CHECKPOINT_PATH.exists() or not DEFAULT_NORMALIZATION_PATH.exists():
            pytest.skip("Local LCNN checkpoint or normalization NPZ not present.")

        mean, std = load_normalization_stats(DEFAULT_NORMALIZATION_PATH)
        assert mean.shape == (60,)
        assert std.shape == (60,)

        loader = LCNNModelLoader(
            checkpoint_path=DEFAULT_CHECKPOINT_PATH,
            normalization_path=DEFAULT_NORMALIZATION_PATH,
        )
        assert loader.checkpoint_exists
        assert loader.normalization_exists
        assert not loader.is_loaded

        artifacts = loader.load()
        assert loader.is_loaded
        assert artifacts.epoch == 2
        assert artifacts.label_mapping == {"bona_fide": 0, "spoof": 1}
        assert count_trainable_parameters(artifacts.model) == 122_882

        loader.unload()
        assert not loader.is_loaded

    def test_missing_checkpoint_and_normalization_raise(self, tmp_path: Path) -> None:
        missing_ckpt = LCNNModelLoader(
            checkpoint_path=tmp_path / "missing.pth",
            normalization_path=DEFAULT_NORMALIZATION_PATH,
        )
        with pytest.raises(AntiSpoofModelNotFoundError):
            missing_ckpt.load()

        with pytest.raises(AntiSpoofModelNotFoundError):
            load_normalization_stats(tmp_path / "missing.npz")


class TestLFCCFeatureExtraction:
    """Verify LFCC feature extraction parity, shape (1,1,60,800), padding, and cropping."""

    def test_lfcc_extraction_short_stereo_resample_and_zero_pad(self) -> None:
        mean = np.zeros(60, dtype=np.float32)
        std = np.ones(60, dtype=np.float32)
        extractor = LCNNFeatureExtractor(mean=mean, std=std)

        # 2.0s stereo at 44.1 kHz -> mono resample to 16 kHz -> ~201 frames (< 800, zero padded)
        wav_bytes = _make_wav_bytes(sample_rate=44100, channels=2, duration_sec=2.0)
        res = extractor.extract(wav_bytes)

        assert res.original_sample_rate == 44100
        assert res.original_channels == 2
        assert res.raw_frame_count < 800
        assert tuple(res.input_tensor.shape) == (1, 1, 60, 800)
        assert res.input_tensor.dtype == torch.float32
        assert torch.all(torch.isfinite(res.input_tensor))
        # Verify zero padding after normalization on trailing frames
        trailing = res.input_tensor[0, 0, :, res.raw_frame_count :]
        assert torch.all(trailing == 0.0)

    def test_lfcc_center_cropping_long_audio_without_peak_norm(self) -> None:
        mean = np.zeros(60, dtype=np.float32)
        std = np.ones(60, dtype=np.float32)
        extractor = LCNNFeatureExtractor(mean=mean, std=std)

        # 10.0s mono at 16 kHz -> ~1001 frames (> 800, center cropped)
        long_wav = _make_wav_bytes(sample_rate=16000, channels=1, duration_sec=10.0)
        res = extractor.extract(long_wav)

        assert res.raw_frame_count > 800
        assert tuple(res.input_tensor.shape) == (1, 1, 60, 800)
        assert torch.all(torch.isfinite(res.input_tensor))

        # Verify no peak normalization alters low-amplitude vs scaled waveforms identically
        quiet_wave = 0.01 * np.sin(2 * np.pi * 300 * np.linspace(0, 1.0, 16000, endpoint=False)).astype(
            np.float32
        )
        loud_wave = 0.5 * np.sin(2 * np.pi * 300 * np.linspace(0, 1.0, 16000, endpoint=False)).astype(
            np.float32
        )
        t_quiet, _ = extractor.extract_from_waveform(quiet_wave)
        t_loud, _ = extractor.extract_from_waveform(loud_wave)
        assert not torch.allclose(t_quiet, t_loud)

    def test_corrupted_or_empty_audio_raises(self) -> None:
        extractor = LCNNFeatureExtractor(
            mean=np.zeros(60, dtype=np.float32),
            std=np.ones(60, dtype=np.float32),
        )
        with pytest.raises(AntiSpoofAudioError):
            extractor.extract(b"")
        with pytest.raises(AntiSpoofAudioError):
            extractor.extract(b"NOT_A_VALID_RIFF_HEADER_PAYLOAD")


class TestLCNNInferenceService:
    """Verify end-to-end LCNN inference and class mapping (0=bonafide, 1=spoof)."""

    @pytest.mark.asyncio
    async def test_service_inference_with_real_checkpoint(self) -> None:
        if not DEFAULT_CHECKPOINT_PATH.exists() or not DEFAULT_NORMALIZATION_PATH.exists():
            pytest.skip("Local LCNN checkpoint or normalization NPZ not present.")

        loader = LCNNModelLoader(
            checkpoint_path=DEFAULT_CHECKPOINT_PATH,
            normalization_path=DEFAULT_NORMALIZATION_PATH,
        )
        service = AntiSpoofInferenceService(loader=loader)

        # Sample 1: Harmonic tone / WAV
        sample_wav = _make_wav_bytes(sample_rate=16000, channels=1, duration_sec=3.0, freq_hz=180.0)
        res1 = await service.check_audio(sample_wav)
        assert res1.predicted_class in (0, 1)
        assert res1.prediction == ("spoof" if res1.predicted_class == 1 else "bonafide")
        assert math.isclose(res1.bonafide_score + res1.spoof_score, 1.0, rel_tol=1e-4, abs_tol=1e-4)
        assert res1.input_shape == [1, 1, 60, 800]
        assert res1.replay_detection_supported is False
        assert res1.processing_time_ms >= 0.0

        # Sample 2: Real FLAC audio from LibriSpeech if available
        flac_candidates = list(Path("datasets/librispeech/test-clean").rglob("*.flac"))[:1]
        if flac_candidates:
            res2 = await service.check_audio(flac_candidates[0])
            assert res2.predicted_class in (0, 1)
            assert math.isclose(res2.bonafide_score + res2.spoof_score, 1.0, rel_tol=1e-4, abs_tol=1e-4)
            assert res2.input_shape == [1, 1, 60, 800]

    @pytest.mark.asyncio
    async def test_class_index_mapping_zero_bonafide_one_spoof(self, tmp_path: Path) -> None:
        """Verify class index 0 -> bonafide and index 1 -> spoof explicitly."""
        # Create two deterministic checkpoints biasing output bias towards class 0 vs class 1
        norm_path = tmp_path / "norm.npz"
        np.savez(norm_path, mean=np.zeros(60, dtype=np.float32), std=np.ones(60, dtype=np.float32))
        wav = _make_wav_bytes(duration_sec=1.5)

        for target_cls, expected_label in [(0, "bonafide"), (1, "spoof")]:
            model = LCNNSmall(num_classes=2)
            with torch.no_grad():
                for p in model.parameters():
                    p.zero_()
                model.classifier[4].bias[0] = 5.0 if target_cls == 0 else -5.0
                model.classifier[4].bias[1] = -5.0 if target_cls == 0 else 5.0

            ckpt_path = tmp_path / f"ckpt_{target_cls}.pth"
            torch.save({"epoch": 1, "model_state_dict": model.state_dict()}, ckpt_path)

            service = AntiSpoofInferenceService(
                loader=LCNNModelLoader(checkpoint_path=ckpt_path, normalization_path=norm_path)
            )
            res = await service.check_audio(wav)
            assert res.predicted_class == target_cls
            assert res.prediction == expected_label
            assert res.is_spoof == (target_cls == 1)
            if target_cls == 0:
                assert res.bonafide_score > 0.99
                assert res.spoof_score < 0.01
            else:
                assert res.spoof_score > 0.99
                assert res.bonafide_score < 0.01


class TestServiceHardening:
    """Verify LFCC caching, bounded upload reading, and timeout/semaphore safety."""

    @pytest.mark.asyncio
    async def test_lfcc_extractor_cached_across_requests(self, tmp_path: Path) -> None:
        norm_path = tmp_path / "norm.npz"
        np.savez(norm_path, mean=np.zeros(60, dtype=np.float32), std=np.ones(60, dtype=np.float32))
        model = LCNNSmall(num_classes=2)
        ckpt_path = tmp_path / "ckpt.pth"
        torch.save({"epoch": 1, "model_state_dict": model.state_dict()}, ckpt_path)

        loader = LCNNModelLoader(checkpoint_path=ckpt_path, normalization_path=norm_path)
        service = AntiSpoofInferenceService(loader=loader)
        wav = _make_wav_bytes(duration_sec=1.2)

        await service.check_audio(wav)
        first_extractor = service._cached_extractor
        assert first_extractor is not None

        await service.check_audio(wav)
        assert service._cached_extractor is first_extractor

        # Reloading artifacts invalidates old cached extractor cleanly
        loader.unload()
        await service.check_audio(wav)
        assert service._cached_extractor is not None
        assert service._cached_extractor is not first_extractor

    @pytest.mark.asyncio
    async def test_bounded_upload_reading_stops_at_limit(self) -> None:
        class _FakeOversizedStream:
            filename = "huge.wav"

            def __init__(self) -> None:
                self.bytes_read = 0

            async def seek(self, pos: int) -> None:
                return None

            async def read(self, size: int = -1) -> bytes:
                chunk_len = 64 * 1024 if size < 0 else size
                self.bytes_read += chunk_len
                return b"\x00" * chunk_len

        service = AntiSpoofInferenceService(max_upload_size_bytes=200_000)
        stream = _FakeOversizedStream()

        with pytest.raises(AntiSpoofPayloadTooLargeError):
            await service._read_audio_bytes(stream)

        # Must stop immediately once exceeding 200,000 bytes (never buffering gigabytes)
        assert stream.bytes_read <= 200_001 + 65_536

    @pytest.mark.asyncio
    async def test_timeout_keeps_semaphore_held_until_worker_exits(self) -> None:
        import asyncio
        import threading

        _reset_antispoof_semaphore(limit=1)
        allow_exit = threading.Event()
        worker_finished = threading.Event()

        service = AntiSpoofInferenceService(inference_timeout_seconds=0.05)

        def _slow_sync(_audio_bytes: bytes):
            try:
                allow_exit.wait(timeout=2.0)
                raise RuntimeError("late worker exit")
            finally:
                worker_finished.set()

        service._run_sync_inference = _slow_sync  # type: ignore[method-assign]
        wav = _make_wav_bytes(duration_sec=1.0)

        try:
            with pytest.raises(AntiSpoofTimeoutError):
                await service.check_audio(wav)

            # While background thread is still running, semaphore permit MUST remain held
            sem = _get_antispoof_semaphore()
            assert sem.locked() is True

            # Let worker thread complete and verify semaphore releases cleanly
            allow_exit.set()
            await asyncio.sleep(0.05)
            assert worker_finished.is_set()
            assert sem.locked() is False
        finally:
            allow_exit.set()
            _reset_antispoof_semaphore()
