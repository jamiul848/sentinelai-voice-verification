"""Configuration models and YAML loader for Sentinel Voice Anti-Spoofing (Stage AS-1)."""

from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator
import torch
import yaml


class PartitionPathsConfig(BaseModel):
    """Relative directory and protocol paths for a single dataset partition."""

    audio_dir: str = Field(..., description="Audio directory relative to track root.")
    protocol_file: str = Field(..., description="Protocol file path relative to track root.")


class TrackDatasetConfig(BaseModel):
    """Dataset layout configuration for an ASVspoof 2019 track (LA or PA)."""

    dataset_id: str = Field(..., description="Dataset identifier (e.g., asvspoof2019_la).")
    track: Literal["LA", "PA"] = Field(..., description="ASVspoof 2019 track name.")
    root_subdir: str = Field(..., description="Subdirectory relative to dataset_root.")
    partitions: Dict[str, PartitionPathsConfig] = Field(
        ..., description="Partition definitions keyed by 'train', 'dev', and 'eval'."
    )


class ReproducibilityConfig(BaseModel):
    """Deterministic seed and device settings prepared for Colab GPU training."""

    seed: int = Field(default=42, ge=0)
    deterministic_cudnn: bool = Field(default=True)
    device_preference: Literal["auto", "cuda", "cpu"] = Field(default="auto")

    @property
    def resolved_device(self) -> str:
        """Resolve 'auto' to 'cuda' if available, else 'cpu'."""
        if self.device_preference == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        return self.device_preference


class AntiSpoofConfig(BaseModel):
    """Top-level Stage AS-1 & Colab preparation configuration."""

    dataset_name: str = Field(default="ASVspoof2019")
    dataset_root: Path = Field(default=Path("datasets/antispoof/ASVspoof2019"))
    output_dir: Path = Field(default=Path("outputs/antispoof"))
    expected_sample_rate: int = Field(default=16000, gt=0)
    expected_channels: int = Field(default=1, gt=0)
    allowed_extensions: List[str] = Field(default_factory=lambda: [".flac", ".wav"])
    binary_label_map: Dict[str, int] = Field(
        default_factory=lambda: {"bonafide": 0, "spoof": 1}
    )
    attack_subtype_map: Dict[str, str] = Field(default_factory=dict)
    tracks: Dict[str, TrackDatasetConfig] = Field(default_factory=dict)
    reproducibility: ReproducibilityConfig = Field(default_factory=ReproducibilityConfig)

    @field_validator("dataset_root", "output_dir", mode="before")
    @classmethod
    def _coerce_path(cls, value: Any) -> Path:
        if isinstance(value, str):
            return Path(value)
        return value  # type: ignore[return-value]


def load_antispoof_config(config_path: Optional[Path] = None) -> AntiSpoofConfig:
    """Load AntiSpoofConfig from a YAML file, or return defaults if omitted.

    Args:
        config_path: Optional path to a YAML configuration file.

    Returns:
        Validated AntiSpoofConfig instance.
    """
    if config_path is None:
        return AntiSpoofConfig()

    resolved = Path(config_path)
    if not resolved.exists():
        raise FileNotFoundError(f"Anti-spoofing config file not found: {resolved}")

    with open(resolved, "r", encoding="utf-8") as handle:
        raw_data = yaml.safe_load(handle) or {}

    return AntiSpoofConfig.model_validate(raw_data)
