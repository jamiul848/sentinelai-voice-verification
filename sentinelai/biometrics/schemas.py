"""Sentinel Voice - Biometric Pipeline API Request & Response Schemas.

Pydantic models governing voice enrollment, probe verification, profile state,
and verification audit log representations.
"""

from datetime import datetime
from typing import Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field


class EnrollmentSampleMetadata(BaseModel):
    """Numerical acoustic metrics for an individual enrollment utterance."""

    model_config = ConfigDict(from_attributes=True)

    duration_sec: float = Field(..., description="Duration in seconds")
    rms_energy: float = Field(..., description="Root-mean-square acoustic energy")
    peak_amplitude: float = Field(..., description="Peak absolute sample amplitude")
    audio_format: str = Field(..., description="Acoustic container format (WAV or FLAC)")
    snr_db: Optional[float] = Field(None, description="Signal-to-noise ratio in decibels")


class EnrollmentResponse(BaseModel):
    """Structured response returned upon successful voice enrollment."""

    model_config = ConfigDict(from_attributes=True)

    profile_id: uuid.UUID = Field(..., description="Unique voice profile identifier")
    user_id: uuid.UUID = Field(..., description="Owning user UUID")
    status: str = Field(..., description="Profile lifecycle status (ACTIVE, REVOKED)")
    sample_count: int = Field(..., description="Number of speech recordings aggregated")
    mean_pairwise_similarity: float = Field(..., description="Intra-session cosine consistency score")
    model_identifier: str = Field(..., description="Speaker recognition neural backbone")
    created_at: datetime = Field(..., description="Profile creation UTC timestamp")
    samples: List[EnrollmentSampleMetadata] = Field(default_factory=list, description="Acoustic metrics per sample")


class VerificationResponse(BaseModel):
    """Structured response returned from live speaker verification evaluation."""

    model_config = ConfigDict(from_attributes=True)

    verification_id: uuid.UUID = Field(..., description="Immutable verification transaction UUID")
    decision: str = Field(..., description="Binary decision: MATCH or NO_MATCH")
    is_match: bool = Field(..., description="Boolean verification outcome")
    similarity_score: float = Field(..., description="Cosine similarity between probe and reference [-1, 1]")
    applied_threshold: float = Field(..., description="Calibrated operational decision threshold applied")
    processing_time_ms: float = Field(..., description="End-to-end inference and evaluation latency in milliseconds")
    model_identifier: str = Field(..., description="Neural model identifier used for verification")
    threshold_version: Optional[str] = Field(None, description="Calibration version tag of applied threshold")
    threshold_id: Optional[uuid.UUID] = Field(None, description="UUID of threshold configuration record")
    timestamp: datetime = Field(..., description="Verification execution timestamp")


class VoiceProfileResponse(BaseModel):
    """Voice profile summary metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Profile UUID")
    user_id: uuid.UUID = Field(..., description="User UUID")
    status: str = Field(..., description="Lifecycle status (ACTIVE, REVOKED)")
    sample_count: int = Field(..., description="Number of enrolled samples")
    mean_pairwise_similarity: float = Field(..., description="Internal centroid consistency score")
    model_identifier: str = Field(..., description="Model identifier")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    revoked_at: Optional[datetime] = Field(None, description="Revocation timestamp if revoked")


class VoiceProfileDetailResponse(VoiceProfileResponse):
    """Voice profile metadata including constituent enrollment sample records."""

    enrollment_records: List[EnrollmentSampleMetadata] = Field(
        default_factory=list,
        description="Acoustic metadata for individual enrollment recordings",
    )


class VerificationHistoryItem(BaseModel):
    """Individual verification transaction entry in user history."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Event UUID")
    decision: str = Field(..., description="MATCH, NO_MATCH, or ERROR")
    is_match: bool = Field(..., description="Verification result")
    similarity_score: Optional[float] = Field(None, description="Observed cosine similarity (nullable on combined failure)")
    applied_threshold: Optional[float] = Field(None, description="Applied threshold (nullable on combined failure)")
    processing_time_ms: float = Field(..., description="Processing latency in ms")
    created_at: datetime = Field(..., description="Event timestamp")
    threshold_id: Optional[uuid.UUID] = Field(None, description="Threshold configuration UUID")
    client_ip: Optional[str] = Field(None, description="Client IP address")
    verification_mode: str = Field("speaker_only", description="speaker_only or combined")
    final_decision: Optional[str] = Field(None, description="ACCEPT or REJECT for combined mode")
    antispoof_decision: Optional[str] = Field(None, description="BONAFIDE, SPOOF, or error status")
    rejection_reason: Optional[str] = Field(None, description="Combined authentication rejection reason")


class VerificationHistoryResponse(BaseModel):
    """Paginated collection of verification audit events."""

    total: int = Field(..., description="Total matching verification records")
    skip: int = Field(..., description="Pagination offset")
    limit: int = Field(..., description="Page size limit")
    items: List[VerificationHistoryItem] = Field(default_factory=list, description="Verification events")


class ReEnrollmentResponse(BaseModel):
    """Response returned when successfully re-enrolling a voiceprint."""

    profile_id: uuid.UUID = Field(..., description="New active profile UUID")
    previous_profile_id: Optional[uuid.UUID] = Field(None, description="Deactivated profile UUID")
    status: str = Field("ACTIVE", description="New profile status")
    sample_count: int = Field(..., description="Number of samples aggregated")
    mean_pairwise_similarity: float = Field(..., description="Centroid consistency")
    message: str = Field(
        "Voiceprint re-enrollment successful. Previous profile was revoked and shredded.",
        description="Status message",
    )


class ProfileRevocationResponse(BaseModel):
    """Response returned upon explicit voice profile revocation."""

    profile_id: uuid.UUID = Field(..., description="Revoked profile UUID")
    status: str = Field("REVOKED", description="Profile status")
    revoked_at: datetime = Field(..., description="Revocation timestamp")
    message: str = Field(
        "Voice profile revoked and biometric vector shredded from storage.",
        description="Status message",
    )


class CombinedVerificationResponse(BaseModel):
    """Unified fail-closed authentication response combining ECAPA-TDNN and LFCC + LCNN."""

    verification_id: uuid.UUID = Field(..., description="Persisted verification audit event UUID")
    final_decision: Literal["ACCEPT", "REJECT"] = Field(
        ..., description="Authoritative server-side combined decision: ACCEPT or REJECT"
    )
    authenticated: bool = Field(
        ..., description="True only when ECAPA matches and LCNN predicts bona fide"
    )
    reason: Literal[
        "ALL_CHECKS_PASSED",
        "SPEAKER_MISMATCH",
        "SPOOF_DETECTED",
        "BOTH_CHECKS_FAILED",
        "SERVICE_UNAVAILABLE",
    ] = Field(..., description="Explicit reason describing acceptance or failure cause")

    # Module 1: Speaker Verification (ECAPA-TDNN)
    speaker_decision: Literal["MATCH", "NO_MATCH", "UNAVAILABLE", "TIMEOUT", "ERROR"] = Field(
        ..., description="ECAPA-TDNN speaker verification outcome"
    )
    speaker_is_match: Optional[bool] = Field(
        None, description="Boolean ECAPA match status (None when unavailable)"
    )
    speaker_similarity_score: Optional[float] = Field(
        None, description="Cosine similarity score in [-1, 1] (not a probability)"
    )
    speaker_applied_threshold: Optional[float] = Field(
        None, description="Active calibrated ECAPA cosine threshold"
    )
    speaker_threshold_version: Optional[str] = Field(
        None, description="Calibration version tag of applied ECAPA threshold"
    )
    speaker_status: Literal["COMPLETED", "UNAVAILABLE", "TIMEOUT", "ERROR"] = Field(
        ..., description="Execution status of ECAPA speaker verification"
    )

    # Module 2: Anti-Spoofing (LFCC + LCNN)
    antispoof_decision: Literal["BONAFIDE", "SPOOF", "UNAVAILABLE", "TIMEOUT", "ERROR"] = Field(
        ..., description="LFCC + LCNN anti-spoofing classification outcome"
    )
    bonafide_score: Optional[float] = Field(
        None, description="Uncalibrated LCNN raw softmax score for class 0 (bonafide)"
    )
    spoof_score: Optional[float] = Field(
        None, description="Uncalibrated LCNN raw softmax score for class 1 (spoof)"
    )
    antispoof_status: Literal["COMPLETED", "UNAVAILABLE", "TIMEOUT", "ERROR"] = Field(
        ..., description="Execution status of LCNN anti-spoofing check"
    )

    processing_time_ms: float = Field(..., description="Total combined evaluation latency in ms")
    audio_duration_sec: Optional[float] = Field(
        None, description="Analyzed recording duration in seconds"
    )
    model_identifiers: Dict[str, str] = Field(
        default_factory=dict,
        description="Identifiers for speaker and anti-spoofing models used",
    )
    experimental: bool = Field(
        default=True,
        description="Explicit flag indicating preliminary anti-spoofing experimental status",
    )
    trained_scope: str = Field(
        default="preliminary_asvspoof2019_la_balanced_subset",
        description="Training provenance of the anti-spoofing model",
    )
    replay_detection_supported: bool = Field(
        default=False,
        description="False: preliminary LCNN was trained on LA only and does not detect replay attacks",
    )
    scope_notice: str = Field(
        default=(
            "Combined authentication uses a preliminary anti-spoofing model trained on a balanced "
            "subset of ASVspoof 2019 Logical Access data. Full benchmark validation has not been "
            "completed. Physical replay attack detection is not supported."
        ),
        description="Explicit experimental capability limitation notice",
    )
    audit_recorded: bool = Field(
        default=True,
        description="Confirms whether the combined transaction audit was persisted to PostgreSQL",
    )
    timestamp: datetime = Field(..., description="UTC timestamp of persisted event")

