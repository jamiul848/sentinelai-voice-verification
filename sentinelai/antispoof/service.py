"""Independent LCNN anti-spoofing inference service.

Executes LFCC feature extraction and LCNN classification completely separately
from ECAPA-TDNN speaker verification, user voice profiles, or database state.
"""

import asyncio
import inspect
import logging
from pathlib import Path
from threading import Lock
import time
from typing import Any, Optional, Tuple

import torch

from sentinelai.antispoof.exceptions import (
    AntiSpoofAudioError,
    AntiSpoofInferenceError,
    AntiSpoofPayloadTooLargeError,
    AntiSpoofTimeoutError,
)
from sentinelai.antispoof.features import LCNNFeatureExtractor, LFCCFeatureConfig
from sentinelai.antispoof.model_arch import LCNN_EXPECTED_INPUT_SHAPE
from sentinelai.antispoof.model_loader import (
    LCNNModelLoader,
    LoadedLCNNArtifacts,
    PRELIMINARY_MODEL_IDENTIFIER,
    get_lcnn_model_loader,
)
from sentinelai.antispoof.schemas import AntiSpoofCheckResponse, AntiSpoofHealthResponse
from sentinelai.config import get_settings

logger = logging.getLogger(__name__)

_UPLOAD_READ_CHUNK_BYTES = 64 * 1024  # 64 KiB bounded stream chunk size

_antispoof_semaphore: Optional[asyncio.Semaphore] = None


def _get_antispoof_semaphore() -> asyncio.Semaphore:
    """Bounded concurrency semaphore isolated from ECAPA inference."""
    global _antispoof_semaphore
    if _antispoof_semaphore is None:
        settings = get_settings()
        _antispoof_semaphore = asyncio.Semaphore(settings.max_concurrent_inferences)
    return _antispoof_semaphore


def _reset_antispoof_semaphore(limit: Optional[int] = None) -> asyncio.Semaphore:
    """Reset the anti-spoofing semaphore (for isolated test fixtures)."""
    global _antispoof_semaphore
    settings = get_settings()
    concurrency = limit if limit is not None else settings.max_concurrent_inferences
    _antispoof_semaphore = asyncio.Semaphore(concurrency)
    return _antispoof_semaphore


def _consume_late_task_exception(task: asyncio.Task[Any]) -> None:
    """Consume exceptions from timed-out background tasks once their OS thread finishes."""
    if not task.cancelled():
        exc = task.exception()
        if exc is not None:
            logger.debug("Background timed-out anti-spoof worker finished with %s", type(exc).__name__)


class AntiSpoofInferenceService:
    """Service orchestrating WAV/FLAC validation, LFCC extraction, and LCNN inference."""

    def __init__(
        self,
        loader: Optional[LCNNModelLoader] = None,
        feature_config: Optional[LFCCFeatureConfig] = None,
        inference_timeout_seconds: Optional[float] = None,
        max_upload_size_bytes: Optional[int] = None,
    ) -> None:
        self.settings = get_settings()
        self.loader = loader or get_lcnn_model_loader()
        self.feature_config = feature_config or LFCCFeatureConfig()
        self.inference_timeout_seconds = (
            inference_timeout_seconds
            if inference_timeout_seconds is not None
            else self.settings.inference_timeout_seconds
        )
        self.max_upload_size_bytes = (
            max_upload_size_bytes
            if max_upload_size_bytes is not None
            else self.settings.max_audio_upload_size_bytes
        )

        # Thread-safe cache for LCNNFeatureExtractor / torchaudio.transforms.LFCC
        self._extractor_lock = Lock()
        self._cached_artifacts_ref: Optional[LoadedLCNNArtifacts] = None
        self._cached_extractor: Optional[LCNNFeatureExtractor] = None

    def _get_or_create_extractor(self, artifacts: LoadedLCNNArtifacts) -> LCNNFeatureExtractor:
        """Return cached LCNNFeatureExtractor bound to the active loaded artifacts."""
        with self._extractor_lock:
            if self._cached_extractor is None or self._cached_artifacts_ref is not artifacts:
                self._cached_extractor = LCNNFeatureExtractor(
                    config=self.feature_config,
                    mean=artifacts.mean,
                    std=artifacts.std,
                )
                self._cached_artifacts_ref = artifacts
            return self._cached_extractor

    def _raise_payload_too_large(self, filename: str, observed_bytes: int) -> None:
        max_mb = max(1, self.max_upload_size_bytes // (1024 * 1024))
        raise AntiSpoofPayloadTooLargeError(
            f"Uploaded audio '{filename}' ({observed_bytes} bytes) exceeds maximum allowed size ({max_mb} MB)."
        )

    async def _read_audio_bytes(self, audio_item: Any) -> Tuple[bytes, str]:
        """Read uploaded audio payload in bounded chunks without buffering unbounded inputs."""
        max_bytes = self.max_upload_size_bytes

        if hasattr(audio_item, "read"):
            filename = getattr(audio_item, "filename", "audio.wav") or "audio.wav"
            declared_size = getattr(audio_item, "size", None)
            if isinstance(declared_size, int) and declared_size > max_bytes:
                self._raise_payload_too_large(filename, declared_size)

            if callable(getattr(audio_item, "seek", None)):
                await audio_item.seek(0)

            read_fn = audio_item.read
            supports_size_arg = False
            try:
                sig = inspect.signature(read_fn)
                supports_size_arg = len(sig.parameters) > 0
            except (TypeError, ValueError):
                supports_size_arg = True

            if supports_size_arg:
                buffer = bytearray()
                while True:
                    remaining = max_bytes - len(buffer)
                    to_read = min(_UPLOAD_READ_CHUNK_BYTES, remaining + 1)
                    chunk = await read_fn(to_read)
                    if not chunk:
                        break
                    buffer.extend(chunk)
                    if len(buffer) > max_bytes:
                        self._raise_payload_too_large(filename, len(buffer))
                data = bytes(buffer)
            else:
                data = await read_fn()
                if len(data) > max_bytes:
                    self._raise_payload_too_large(filename, len(data))

        elif isinstance(audio_item, bytes):
            filename = "audio.wav"
            if len(audio_item) > max_bytes:
                self._raise_payload_too_large(filename, len(audio_item))
            data = audio_item

        elif isinstance(audio_item, (str, Path)):
            p = Path(audio_item)
            filename = p.name
            if p.exists() and p.is_file():
                file_size = p.stat().st_size
                if file_size > max_bytes:
                    self._raise_payload_too_large(filename, file_size)
            with open(p, "rb") as handle:
                chunk = handle.read(max_bytes + 1)
            if len(chunk) > max_bytes:
                self._raise_payload_too_large(filename, len(chunk))
            data = chunk

        else:
            raise AntiSpoofAudioError(f"Unsupported audio input type: {type(audio_item).__name__}")

        if len(data) == 0:
            raise AntiSpoofAudioError(f"Uploaded audio '{filename}' is empty (0 bytes).")

        return data, filename

    def _run_sync_inference(self, audio_bytes: bytes) -> AntiSpoofCheckResponse:
        """Execute LFCC extraction and LCNN forward pass synchronously inside worker thread."""
        start = time.perf_counter()

        artifacts = self.loader.load()
        extractor = self._get_or_create_extractor(artifacts)
        feat_result = extractor.extract(audio_bytes)
        input_tensor = feat_result.input_tensor

        if tuple(input_tensor.shape) != LCNN_EXPECTED_INPUT_SHAPE:
            raise AntiSpoofInferenceError(
                f"Unexpected LFCC input tensor shape {tuple(input_tensor.shape)}; "
                f"expected {LCNN_EXPECTED_INPUT_SHAPE}."
            )

        try:
            with torch.no_grad():
                logits = artifacts.model(input_tensor.to(artifacts.device))
        except Exception as exc:
            raise AntiSpoofInferenceError(f"LCNN forward pass failed: {exc}") from exc

        if logits.shape != (1, 2) or not torch.all(torch.isfinite(logits)):
            raise AntiSpoofInferenceError(
                f"Invalid LCNN output logits: shape={tuple(logits.shape)}, finite={bool(torch.all(torch.isfinite(logits)))}."
            )

        probs = torch.softmax(logits, dim=-1).squeeze(0)
        bonafide_score = float(probs[0].item())
        spoof_score = float(probs[1].item())

        # Standard argmax over preliminary 2-class softmax outputs (0 = bona fide, 1 = spoof).
        # Explicitly does NOT apply the small-subset EER dev_threshold as a production gate.
        predicted_class = 1 if spoof_score > bonafide_score else 0
        prediction = "spoof" if predicted_class == 1 else "bonafide"
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        return AntiSpoofCheckResponse(
            prediction=prediction,
            predicted_class=predicted_class,
            is_spoof=(predicted_class == 1),
            bonafide_score=round(bonafide_score, 6),
            spoof_score=round(spoof_score, 6),
            processing_time_ms=elapsed_ms,
            audio_duration_sec=round(feat_result.duration_sec, 4),
            input_shape=list(input_tensor.shape),
            model_identifier=PRELIMINARY_MODEL_IDENTIFIER,
        )

    async def check_audio(self, audio_file: Any) -> AntiSpoofCheckResponse:
        """Validate upload and run bounded, timeout-protected asynchronous LCNN inference."""
        audio_bytes, _filename = await self._read_audio_bytes(audio_file)

        semaphore = _get_antispoof_semaphore()
        await semaphore.acquire()

        # Worker task retains the semaphore permit until its underlying thread actually finishes,
        # preventing overcommitment if an asyncio timeout returns before the worker thread exits.
        async def _guarded_worker() -> AntiSpoofCheckResponse:
            try:
                return await asyncio.to_thread(self._run_sync_inference, audio_bytes)
            finally:
                semaphore.release()

        worker_task = asyncio.create_task(_guarded_worker())
        try:
            return await asyncio.wait_for(
                asyncio.shield(worker_task),
                timeout=self.inference_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            worker_task.add_done_callback(_consume_late_task_exception)
            logger.error(
                "Anti-spoofing LCNN inference timed out after %.2fs.",
                self.inference_timeout_seconds,
            )
            raise AntiSpoofTimeoutError(
                "Anti-spoofing inference timed out."
            ) from exc

    def get_health(self) -> AntiSpoofHealthResponse:
        """Inspect LCNN artifact readiness without forcing model weights into memory."""
        ckpt_ok = self.loader.checkpoint_exists
        norm_ok = self.loader.normalization_exists
        try:
            device_str = str(self.loader.get_device())
        except Exception:
            device_str = "unavailable"

        return AntiSpoofHealthResponse(
            status="available" if (ckpt_ok and norm_ok) else "missing_artifacts",
            model_identifier=PRELIMINARY_MODEL_IDENTIFIER,
            checkpoint_exists=ckpt_ok,
            normalization_exists=norm_ok,
            is_loaded=self.loader.is_loaded,
            device=device_str,
            trained_scope="preliminary_asvspoof2019_la_balanced_subset",
            replay_detection_supported=False,
        )
