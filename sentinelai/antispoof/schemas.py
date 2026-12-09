"""Pydantic schemas for the independent LCNN anti-spoofing inference API."""

from typing import List, Literal
from pydantic import BaseModel, Field


class AntiSpoofCheckResponse(BaseModel):
    """Structured response returned by POST /api/v1/antispoof/check."""

    prediction: Literal["bonafide", "spoof"] = Field(
        ...,
        description="Predicted class label ('bonafide' for class 0, 'spoof' for class 1).",
    )
    predicted_class: int = Field(
        ...,
        ge=0,
        le=1,
        description="Numeric class index: 0 = bona fide, 1 = spoof.",
    )
    is_spoof: bool = Field(
        ...,
        description="True if predicted_class == 1 (spoof), False if predicted_class == 0 (bonafide).",
    )
    bonafide_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Softmax probability assigned to class 0 (bona fide).",
    )
    spoof_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Softmax probability assigned to class 1 (spoof).",
    )
    processing_time_ms: float = Field(
        ...,
        ge=0.0,
        description="End-to-end preprocessing and LCNN inference latency in milliseconds.",
    )
    audio_duration_sec: float = Field(
        ...,
        ge=0.0,
        description="Analyzed recording duration in seconds at 16 kHz.",
    )
    input_shape: List[int] = Field(
        ...,
        description="Model input tensor shape fed to LCNNSmall ([1, 1, 60, 800]).",
    )
    model_identifier: str = Field(
        ...,
        description="Anti-spoofing model identifier.",
    )
    trained_scope: str = Field(
        default="preliminary_asvspoof2019_la_balanced_subset",
        description="Training provenance tag noting balanced-subset preliminary status.",
    )
    replay_detection_supported: bool = Field(
        default=False,
        description="Explicit capability flag: False because this preliminary model was trained on LA only.",
    )
    scope_notice: str = Field(
        default=(
            "Preliminary ASVspoof 2019 LA-trained LCNN model (balanced subset). "
            "Not calibrated on full dev/eval benchmarks and does not detect physical replay attacks."
        ),
        description="Explicit research limitation and non-production notice.",
    )


class AntiSpoofHealthResponse(BaseModel):
    """Non-loading status response for anti-spoofing diagnostics."""

    status: str
    model_identifier: str
    checkpoint_exists: bool
    normalization_exists: bool
    is_loaded: bool
    device: str
    trained_scope: str
    replay_detection_supported: bool
