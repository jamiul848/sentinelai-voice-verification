"""Shared temporary fixtures and tiny synthetic WAV helpers for AS-1 unit tests."""

from pathlib import Path
from typing import Callable, List
import numpy as np
import pytest
import soundfile as sf

from sentinelai.antispoof.protocol import (
    OFFICIAL_AUDIO_DIRNAMES,
    OFFICIAL_PROTOCOL_DIRNAMES,
    OFFICIAL_PROTOCOL_FILENAMES,
)


def write_tiny_wav(
    path: Path,
    sample_rate: int = 16000,
    channels: int = 1,
    duration_sec: float = 0.25,
) -> Path:
    """Write a tiny synthetic WAV file in temporary test storage."""
    path.parent.mkdir(parents=True, exist_ok=True)
    num_samples = int(sample_rate * duration_sec)
    t = np.linspace(0.0, duration_sec, num_samples, endpoint=False)
    wave = (0.25 * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)
    if channels > 1:
        data = np.column_stack([wave for _ in range(channels)])
    else:
        data = wave
    sf.write(str(path), data, sample_rate, format="WAV", subtype="PCM_16")
    return path


@pytest.fixture
def build_asvspoof_fixture(tmp_path: Path) -> Callable[..., Path]:
    """Factory fixture building clean mini ASVspoof 2019 LA or PA directory trees."""

    def _builder(track: str = "LA", include_eval: bool = True) -> Path:
        norm_track = track.upper()
        root = tmp_path / f"ASVspoof2019_{norm_track}"
        proto_dir = root / OFFICIAL_PROTOCOL_DIRNAMES[norm_track]
        proto_dir.mkdir(parents=True, exist_ok=True)

        if norm_track == "LA":
            rows_by_part = {
                "train": [
                    "LA_0001 LA_T_0000001 - - bonafide",
                    "LA_0001 LA_T_0000002 - A01 spoof",
                    "LA_0002 LA_T_0000003 - A05 spoof",
                ],
                "dev": [
                    "LA_0003 LA_D_0000001 - - bonafide",
                    "LA_0004 LA_D_0000002 - A02 spoof",
                ],
                "eval": [
                    "LA_0005 LA_E_0000001 - - bonafide",
                    "LA_0006 LA_E_0000002 - A10 spoof",
                    "LA_0006 LA_E_0000003 - A17 spoof",
                ],
            }
        else:
            rows_by_part = {
                "train": [
                    "PA_0001 PA_T_0000001 aaa - bonafide",
                    "PA_0002 PA_T_0000002 aba AA spoof",
                ],
                "dev": [
                    "PA_0003 PA_D_0000001 baa - bonafide",
                    "PA_0004 PA_D_0000002 cba BC spoof",
                ],
                "eval": [
                    "PA_0005 PA_E_0000001 aaa - bonafide",
                    "PA_0006 PA_E_0000002 ccc CC spoof",
                ],
            }

        partitions: List[str] = ["train", "dev"] + (["eval"] if include_eval else [])
        for part in partitions:
            proto_path = proto_dir / OFFICIAL_PROTOCOL_FILENAMES[norm_track][part]
            audio_dir = root / OFFICIAL_AUDIO_DIRNAMES[norm_track][part]
            audio_dir.mkdir(parents=True, exist_ok=True)

            lines = rows_by_part[part]
            proto_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            for line in lines:
                protocol_id = line.split()[1]
                write_tiny_wav(audio_dir / f"{protocol_id}.wav")

        return root

    return _builder
