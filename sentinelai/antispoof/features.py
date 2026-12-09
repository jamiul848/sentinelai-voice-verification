"""Independent LFCC feature extraction for LCNN anti-spoofing inference.

Reproduces the exact preprocessing pipeline from SentinelAI_ECAPA_Training.ipynb:
1. Load audio with SoundFile as float32.
2. Convert stereo/multi-channel to mono by averaging channels.
3. Resample to 16 kHz when required (no additional waveform peak normalization).
4. Extract 60-dim LFCC features via torchaudio.transforms.LFCC.
5. Normalize using training-set mean/std from NPZ: (features - mean) / std.
6. Center-crop recordings > 800 frames or zero-pad recordings < 800 frames after normalization.
7. Transpose to (60, 800) and reshape to (1, 1, 60, 800) float32 tensor.
"""

from dataclasses import dataclass
import io
from pathlib import Path
from typing import Tuple, Union

import librosa
import numpy as np
import soundfile as sf
import torch
import torchaudio.transforms as T

from sentinelai.antispoof.exceptions import AntiSpoofAudioError, AntiSpoofModelLoadError, AntiSpoofModelNotFoundError
from sentinelai.audio.exceptions import SentinelAudioError
from sentinelai.audio.validator import validate_audio_header


DEFAULT_NORMALIZATION_PATH = Path("models/antispoof/lcnn_normalization.npz")


@dataclass(frozen=True)
class LFCCFeatureConfig:
    """Immutable LFCC preprocessing hyperparameters matching Colab training."""

    sample_rate: int = 16000
    n_filter: int = 128
    n_lfcc: int = 60
    n_fft: int = 512
    win_length: int = 400
    hop_length: int = 160
    center: bool = True
    fixed_frames: int = 800
    min_duration_sec: float = 0.25
    max_duration_sec: float = 60.0
    supported_formats: Tuple[str, ...] = ("WAV", "FLAC")


@dataclass
class LFCCExtractionResult:
    """Output container from LCNN feature extraction."""

    input_tensor: torch.Tensor
    duration_sec: float
    original_sample_rate: int
    original_channels: int
    raw_frame_count: int


def load_normalization_stats(npz_path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Load training-set mean (60,) and std (60,) from an NPZ archive."""
    resolved = Path(npz_path)
    if not resolved.exists() or not resolved.is_file():
        raise AntiSpoofModelNotFoundError(
            f"Anti-spoofing normalization statistics file not found: {resolved}"
        )

    try:
        with np.load(resolved) as data:
            if "mean" not in data or "std" not in data:
                raise AntiSpoofModelLoadError(
                    f"Normalization NPZ missing required 'mean'/'std' keys. Found: {list(data.files)}"
                )
            mean = np.asarray(data["mean"], dtype=np.float32)
            std = np.asarray(data["std"], dtype=np.float32)
    except (AntiSpoofModelLoadError, AntiSpoofModelNotFoundError):
        raise
    except Exception as exc:
        raise AntiSpoofModelLoadError(f"Failed to load normalization NPZ '{resolved}': {exc}") from exc

    if mean.shape != (60,) or std.shape != (60,):
        raise AntiSpoofModelLoadError(
            f"Expected mean/std shape (60,), got mean={mean.shape}, std={std.shape}."
        )
    if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(std)):
        raise AntiSpoofModelLoadError("Normalization statistics contain NaN or Inf values.")
    if np.any(std <= 0):
        raise AntiSpoofModelLoadError("Normalization std contains zero or negative values.")

    return mean, std


class LCNNFeatureExtractor:
    """Extracts normalized [1, 1, 60, 800] LFCC tensors without ECAPA peak scaling."""

    def __init__(
        self,
        config: LFCCFeatureConfig | None = None,
        mean: np.ndarray | None = None,
        std: np.ndarray | None = None,
        normalization_path: Path = DEFAULT_NORMALIZATION_PATH,
    ) -> None:
        self.config = config or LFCCFeatureConfig()
        if mean is not None and std is not None:
            self.mean = np.asarray(mean, dtype=np.float32)
            self.std = np.asarray(std, dtype=np.float32)
        else:
            self.mean, self.std = load_normalization_stats(normalization_path)

        if self.mean.shape != (self.config.n_lfcc,) or self.std.shape != (self.config.n_lfcc,):
            raise AntiSpoofModelLoadError(
                f"Normalization stats shape mismatch: expected ({self.config.n_lfcc},), "
                f"got mean={self.mean.shape}, std={self.std.shape}."
            )

        self._lfcc_transform = T.LFCC(
            sample_rate=self.config.sample_rate,
            n_filter=self.config.n_filter,
            n_lfcc=self.config.n_lfcc,
            speckwargs={
                "n_fft": self.config.n_fft,
                "win_length": self.config.win_length,
                "hop_length": self.config.hop_length,
                "center": self.config.center,
            },
        )

    def load_waveform(self, source: Union[bytes, io.BytesIO, str, Path]) -> Tuple[np.ndarray, int, int]:
        """Decode WAV/FLAC audio via SoundFile as float32 without waveform peak normalization."""
        try:
            validate_audio_header(source, allowed_formats=self.config.supported_formats)
        except SentinelAudioError as exc:
            raise AntiSpoofAudioError(str(exc)) from exc
        except FileNotFoundError as exc:
            raise AntiSpoofAudioError(str(exc)) from exc

        try:
            if isinstance(source, bytes):
                if len(source) == 0:
                    raise AntiSpoofAudioError("Uploaded audio payload is empty (0 bytes).")
                with io.BytesIO(source) as buf:
                    audio, sr = sf.read(buf, dtype="float32", always_2d=False)
            elif isinstance(source, io.BytesIO):
                source.seek(0)
                audio, sr = sf.read(source, dtype="float32", always_2d=False)
            elif isinstance(source, (str, Path)):
                path = Path(source)
                audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
            else:
                raise AntiSpoofAudioError(f"Unsupported audio source type: {type(source).__name__}")
        except AntiSpoofAudioError:
            raise
        except Exception as exc:
            raise AntiSpoofAudioError(f"Failed to decode audio recording: {exc}") from exc

        if audio.size == 0 or sr <= 0:
            raise AntiSpoofAudioError("Audio recording contains no samples or invalid sample rate.")

        if not np.all(np.isfinite(audio)):
            raise AntiSpoofAudioError("Audio recording contains NaN or Inf sample values.")

        original_channels = 1 if audio.ndim == 1 else int(audio.shape[1])
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1, dtype=np.float32)
        else:
            audio = np.asarray(audio, dtype=np.float32)

        duration_sec = float(len(audio)) / float(sr)
        if duration_sec < self.config.min_duration_sec:
            raise AntiSpoofAudioError(
                f"Audio duration ({duration_sec:.2f}s) is shorter than minimum {self.config.min_duration_sec:.2f}s."
            )
        if duration_sec > self.config.max_duration_sec:
            raise AntiSpoofAudioError(
                f"Audio duration ({duration_sec:.2f}s) exceeds maximum {self.config.max_duration_sec:.2f}s."
            )

        if sr != self.config.sample_rate:
            audio = librosa.resample(
                audio,
                orig_sr=int(sr),
                target_sr=self.config.sample_rate,
            ).astype(np.float32)

        return audio, int(sr), original_channels

    def extract_from_waveform(self, waveform: np.ndarray) -> Tuple[torch.Tensor, int]:
        """Extract normalized (1, 1, 60, 800) LFCC tensor from a 16 kHz mono float32 waveform."""
        mono = np.asarray(waveform, dtype=np.float32)
        if mono.ndim != 1 or mono.size == 0:
            raise AntiSpoofAudioError("Expected non-empty 1D mono waveform for LFCC extraction.")

        wav_tensor = torch.from_numpy(mono).unsqueeze(0)  # (1, samples)
        with torch.no_grad():
            # torchaudio LFCC output shape: (1, n_lfcc=60, frames)
            lfcc = self._lfcc_transform(wav_tensor)

        # Convert to float32 numpy with shape (frames, 60)
        features = lfcc.squeeze(0).transpose(0, 1).cpu().numpy().astype(np.float32)
        raw_frames = int(features.shape[0])

        # Apply training-set mean/std normalization before zero padding
        normalized = ((features - self.mean) / self.std).astype(np.float32)

        target_frames = self.config.fixed_frames
        if raw_frames > target_frames:
            # Center crop long recordings (matches development preprocessing)
            start = (raw_frames - target_frames) // 2
            aligned = normalized[start : start + target_frames, :]
        elif raw_frames < target_frames:
            # Zero-pad short recordings after normalization
            pad_len = target_frames - raw_frames
            aligned = np.pad(
                normalized,
                ((0, pad_len), (0, 0)),
                mode="constant",
                constant_values=0.0,
            ).astype(np.float32)
        else:
            aligned = normalized

        # Transpose (800, 60) -> (60, 800) and add batch + channel dims -> (1, 1, 60, 800)
        transposed = aligned.T.copy()
        model_input = torch.from_numpy(transposed).unsqueeze(0).unsqueeze(0).to(torch.float32)
        return model_input, raw_frames

    def extract(self, source: Union[bytes, io.BytesIO, str, Path]) -> LFCCExtractionResult:
        """Full audio load, 16 kHz mono conversion, LFCC extraction, normalization, and shaping."""
        waveform, orig_sr, orig_ch = self.load_waveform(source)
        duration_sec = float(len(waveform)) / float(self.config.sample_rate)
        model_input, raw_frames = self.extract_from_waveform(waveform)
        return LFCCExtractionResult(
            input_tensor=model_input,
            duration_sec=duration_sec,
            original_sample_rate=orig_sr,
            original_channels=orig_ch,
            raw_frame_count=raw_frames,
        )
