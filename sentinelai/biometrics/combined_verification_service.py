"""Sentinel Voice - Combined Speaker Verification & Anti-Spoofing Service.

Implements a unified, fail-closed server-side authentication workflow combining:
1. ECAPA-TDNN Speaker Verification (existing pipeline via BiometricVerificationService).
2. LFCC + LCNN Anti-Spoofing Check (existing pipeline via AntiSpoofInferenceService).

Audio is uploaded once and reused as raw bytes while preserving each model's
independent preprocessing pipeline (ECAPA peak-normalized AudioPreprocessor vs
LCNN unnormalized SoundFile + torchaudio LFCC).
"""

import asyncio
from dataclasses import dataclass
import inspect
import logging
import time
from typing import Any, Optional, Tuple

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from sentinelai.antispoof.exceptions import (
    AntiSpoofAudioError,
    AntiSpoofInferenceError,
    AntiSpoofModelLoadError,
    AntiSpoofModelNotFoundError,
    AntiSpoofTimeoutError,
)
from sentinelai.antispoof.model_loader import PRELIMINARY_MODEL_IDENTIFIER
from sentinelai.antispoof.schemas import AntiSpoofCheckResponse
from sentinelai.antispoof.service import AntiSpoofInferenceService
from sentinelai.audio.exceptions import SentinelAudioError
from sentinelai.biometrics.combined_decision import (
    SubsystemStatusType,
    evaluate_combined_decision,
)
from sentinelai.biometrics.concurrency import get_inference_semaphore
from sentinelai.biometrics.exceptions import (
    AuditPersistenceError,
    BiometricConsentRequiredError,
    InvalidEnrollmentAudioError,
    PayloadTooLargeBiometricError,
    ProfileNotFoundError,
    ProfileRevokedError,
)
from sentinelai.biometrics.schemas import CombinedVerificationResponse
from sentinelai.biometrics.verification_service import BiometricVerificationService
from sentinelai.config import get_settings
from sentinelai.database.models.user import User
from sentinelai.database.repositories.audit_repository import AuditRepository
from sentinelai.database.repositories.consent_repository import ConsentRepository
from sentinelai.database.repositories.profile_repository import ProfileRepository
from sentinelai.database.repositories.threshold_repository import ThresholdRepository
from sentinelai.database.repositories.verification_repository import VerificationRepository
from sentinelai.speaker.similarity import compute_cosine_similarity

logger = logging.getLogger(__name__)

_UPLOAD_CHUNK_BYTES = 64 * 1024


@dataclass
class _SpeakerEvalResult:
    status: SubsystemStatusType
    decision: str  # MATCH, NO_MATCH, UNAVAILABLE, TIMEOUT, ERROR
    is_match: Optional[bool]
    similarity_score: Optional[float]
    applied_threshold: Optional[float]
    threshold_id: Any
    threshold_version: Optional[str]
    model_identifier: str


@dataclass
class _AntiSpoofEvalResult:
    status: SubsystemStatusType
    decision: str  # BONAFIDE, SPOOF, UNAVAILABLE, TIMEOUT, ERROR
    is_spoof: Optional[bool]
    bonafide_score: Optional[float]
    spoof_score: Optional[float]
    duration_sec: Optional[float]
    model_identifier: str
    trained_scope: str
    replay_detection_supported: bool
    scope_notice: str


class CombinedVerificationService:
    """Orchestrates unified ECAPA-TDNN + LCNN authentication with fail-closed persistence."""

    def __init__(
        self,
        session: AsyncSession,
        speaker_service: Optional[BiometricVerificationService] = None,
        antispoof_service: Optional[AntiSpoofInferenceService] = None,
    ) -> None:
        self.session = session
        self.settings = get_settings()
        self.speaker_service = speaker_service or BiometricVerificationService(session=session)
        self.antispoof_service = antispoof_service or AntiSpoofInferenceService()

        self.consent_repo = ConsentRepository(session)
        self.profile_repo = ProfileRepository(session)
        self.threshold_repo = ThresholdRepository(session)
        self.verification_repo = VerificationRepository(session)
        self.audit_repo = AuditRepository(session)

    async def _read_upload_once(self, audio_item: Any) -> Tuple[bytes, str]:
        """Read uploaded audio payload once using chunk-bounded memory limits."""
        max_bytes = self.settings.max_audio_upload_size_bytes

        if hasattr(audio_item, "read"):
            filename = getattr(audio_item, "filename", "probe.wav") or "probe.wav"
            declared_size = getattr(audio_item, "size", None)
            if isinstance(declared_size, int) and declared_size > max_bytes:
                max_mb = max(1, max_bytes // (1024 * 1024))
                raise PayloadTooLargeBiometricError(
                    f"Audio upload '{filename}' ({declared_size} bytes) exceeds maximum size of {max_mb} MB."
                )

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
                buf = bytearray()
                while True:
                    remaining = max_bytes - len(buf)
                    to_read = min(_UPLOAD_CHUNK_BYTES, remaining + 1)
                    chunk = await read_fn(to_read)
                    if not chunk:
                        break
                    buf.extend(chunk)
                    if len(buf) > max_bytes:
                        max_mb = max(1, max_bytes // (1024 * 1024))
                        raise PayloadTooLargeBiometricError(
                            f"Audio upload '{filename}' exceeds maximum allowed size of {max_mb} MB."
                        )
                data = bytes(buf)
            else:
                data = await read_fn()
                if len(data) > max_bytes:
                    max_mb = max(1, max_bytes // (1024 * 1024))
                    raise PayloadTooLargeBiometricError(
                        f"Audio upload '{filename}' exceeds maximum allowed size of {max_mb} MB."
                    )
        elif isinstance(audio_item, bytes):
            filename = "probe.wav"
            if len(audio_item) > max_bytes:
                max_mb = max(1, max_bytes // (1024 * 1024))
                raise PayloadTooLargeBiometricError(
                    f"Audio upload '{filename}' exceeds maximum allowed size of {max_mb} MB."
                )
            data = audio_item
        else:
            raise InvalidEnrollmentAudioError(
                f"Unsupported audio input type: {type(audio_item).__name__}"
            )

        if len(data) == 0:
            raise InvalidEnrollmentAudioError(f"Uploaded audio '{filename}' is empty (0 bytes).")

        return data, filename

    async def _evaluate_speaker(
        self,
        prep_result: Any,
        ref_embedding: Any,
        filename: str,
        profile_model_id: str,
        applied_threshold: float,
        threshold_id: Any,
        threshold_version: str,
    ) -> _SpeakerEvalResult:
        """Run bounded ECAPA embedding extraction and cosine decision safely."""
        try:
            async with get_inference_semaphore():
                emb_result = await asyncio.wait_for(
                    asyncio.to_thread(
                        self.speaker_service.extractor.extract,
                        prep_result,
                        source_id=filename,
                    ),
                    timeout=self.settings.inference_timeout_seconds,
                )
            probe_embedding = emb_result.embedding
            similarity = float(compute_cosine_similarity(probe_embedding, ref_embedding))
            is_match = similarity >= applied_threshold
            return _SpeakerEvalResult(
                status="COMPLETED",
                decision="MATCH" if is_match else "NO_MATCH",
                is_match=is_match,
                similarity_score=round(similarity, 6),
                applied_threshold=round(applied_threshold, 6),
                threshold_id=threshold_id,
                threshold_version=threshold_version,
                model_identifier=profile_model_id,
            )
        except asyncio.TimeoutError:
            logger.error("Combined verification: ECAPA speaker inference timed out.")
            return _SpeakerEvalResult(
                status="TIMEOUT",
                decision="TIMEOUT",
                is_match=None,
                similarity_score=None,
                applied_threshold=round(applied_threshold, 6),
                threshold_id=threshold_id,
                threshold_version=threshold_version,
                model_identifier=profile_model_id,
            )
        except Exception as err:
            logger.error("Combined verification: ECAPA speaker inference failed: %s", type(err).__name__)
            return _SpeakerEvalResult(
                status="UNAVAILABLE",
                decision="UNAVAILABLE",
                is_match=None,
                similarity_score=None,
                applied_threshold=round(applied_threshold, 6),
                threshold_id=threshold_id,
                threshold_version=threshold_version,
                model_identifier=profile_model_id,
            )

    async def _evaluate_antispoof(self, audio_bytes: bytes) -> _AntiSpoofEvalResult:
        """Run independent LCNN anti-spoofing analysis on the same raw audio bytes."""
        default_scope = "preliminary_asvspoof2019_la_balanced_subset"
        default_notice = (
            "Combined authentication uses a preliminary anti-spoofing model trained on a balanced "
            "subset of ASVspoof 2019 Logical Access data. Full benchmark validation has not been "
            "completed. Physical replay attack detection is not supported."
        )

        try:
            res: AntiSpoofCheckResponse = await self.antispoof_service.check_audio(audio_bytes)
            if res.predicted_class not in (0, 1) or res.prediction not in ("bonafide", "spoof"):
                raise AntiSpoofInferenceError("Invalid prediction label returned by LCNN service.")

            return _AntiSpoofEvalResult(
                status="COMPLETED",
                decision="SPOOF" if res.is_spoof else "BONAFIDE",
                is_spoof=res.is_spoof,
                bonafide_score=res.bonafide_score,
                spoof_score=res.spoof_score,
                duration_sec=res.audio_duration_sec,
                model_identifier=res.model_identifier,
                trained_scope=res.trained_scope,
                replay_detection_supported=res.replay_detection_supported,
                scope_notice=default_notice,
            )
        except AntiSpoofAudioError:
            raise
        except AntiSpoofTimeoutError:
            logger.error("Combined verification: LCNN anti-spoofing inference timed out.")
            return _AntiSpoofEvalResult(
                status="TIMEOUT",
                decision="TIMEOUT",
                is_spoof=None,
                bonafide_score=None,
                spoof_score=None,
                duration_sec=None,
                model_identifier=PRELIMINARY_MODEL_IDENTIFIER,
                trained_scope=default_scope,
                replay_detection_supported=False,
                scope_notice=default_notice,
            )
        except (AntiSpoofModelNotFoundError, AntiSpoofModelLoadError) as err:
            logger.error("Combined verification: LCNN model unavailable: %s", type(err).__name__)
            return _AntiSpoofEvalResult(
                status="UNAVAILABLE",
                decision="UNAVAILABLE",
                is_spoof=None,
                bonafide_score=None,
                spoof_score=None,
                duration_sec=None,
                model_identifier=PRELIMINARY_MODEL_IDENTIFIER,
                trained_scope=default_scope,
                replay_detection_supported=False,
                scope_notice=default_notice,
            )
        except Exception as err:
            logger.error("Combined verification: LCNN inference failed: %s", type(err).__name__)
            return _AntiSpoofEvalResult(
                status="ERROR",
                decision="ERROR",
                is_spoof=None,
                bonafide_score=None,
                spoof_score=None,
                duration_sec=None,
                model_identifier=PRELIMINARY_MODEL_IDENTIFIER,
                trained_scope=default_scope,
                replay_detection_supported=False,
                scope_notice=default_notice,
            )

    async def verify_combined(
        self,
        user: User,
        audio_file: Any,
        client_ip: Optional[str] = None,
    ) -> CombinedVerificationResponse:
        """Execute unified fail-closed ECAPA + LCNN authentication for an authenticated user."""
        start_time = time.perf_counter()

        # 1. Enforce legal biometric consent
        has_consent = await self.consent_repo.has_active_consent(user.id)
        if not has_consent:
            raise BiometricConsentRequiredError(
                "Biometric verification requires explicit user consent (GDPR / BIPA). "
                "Please grant consent before submitting voice verification requests."
            )

        # 2. Enforce active voice profile & decrypt reference centroid
        profile = await self.profile_repo.get_active_profile_by_user(user.id)
        if profile is None:
            raise ProfileNotFoundError(
                "No active voice profile found for this user. Please complete voice enrollment first."
            )
        if profile.status != "ACTIVE":
            raise ProfileRevokedError(
                "Your voice profile is revoked and cannot be verified against."
            )

        ref_embedding = self.speaker_service.storage.load_profile_vector(
            user_id=user.id,
            profile_id=profile.id,
            storage_path=profile.embedding_storage_path,
            expected_sha256=profile.embedding_sha256,
        )

        # 3. Read uploaded audio payload once
        audio_bytes, filename = await self._read_upload_once(audio_file)

        # 4. Validate acoustic input via ECAPA's AudioPreprocessor (rejects invalid WAV/FLAC/empty/clipped)
        try:
            prep_result = self.speaker_service.preprocessor.process(audio_bytes, source_id=filename)
        except SentinelAudioError as err:
            raise InvalidEnrollmentAudioError(
                f"Probe audio ({filename}) failed acoustic validation: {err.message}"
            ) from err
        except Exception as err:
            raise InvalidEnrollmentAudioError(
                f"Probe audio ({filename}) could not be preprocessed."
            ) from err

        # 5. Fetch active calibrated threshold cleanly on DB session before running neural inference
        threshold_config = await self.threshold_repo.get_active_threshold(
            model_identifier=profile.model_identifier
        )
        if threshold_config is not None:
            applied_threshold = float(threshold_config.threshold_value)
            threshold_id = threshold_config.id
            threshold_version = threshold_config.version_tag
        else:
            applied_threshold = float(self.settings.default_threshold)
            threshold_id = None
            threshold_version = "default_fallback"

        # 6. Run ECAPA speaker evaluation and LCNN anti-spoofing evaluation on the same audio bytes
        speaker_res = await self._evaluate_speaker(
            prep_result=prep_result,
            ref_embedding=ref_embedding,
            filename=filename,
            profile_model_id=profile.model_identifier,
            applied_threshold=applied_threshold,
            threshold_id=threshold_id,
            threshold_version=threshold_version,
        )

        try:
            antispoof_res = await self._evaluate_antispoof(audio_bytes)
        except AntiSpoofAudioError as err:
            raise InvalidEnrollmentAudioError(
                f"Probe audio ({filename}) failed anti-spoofing audio validation: {err}"
            ) from err

        # 7. Authoritative server-side fail-closed decision engine
        outcome = evaluate_combined_decision(
            speaker_status=speaker_res.status,
            speaker_is_match=speaker_res.is_match,
            antispoof_status=antispoof_res.status,
            antispoof_is_spoof=antispoof_res.is_spoof,
        )

        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        model_ids = {
            "speaker": speaker_res.model_identifier,
            "antispoof": antispoof_res.model_identifier,
        }

        # Map legacy `decision` column safely so admin analytics do NOT count rejected spoofs as MATCH
        legacy_decision = (
            "MATCH"
            if outcome.authenticated
            else ("ERROR" if outcome.reason == "SERVICE_UNAVAILABLE" else "NO_MATCH")
        )

        # 8. Persist unified audit transaction (fail-closed if audit commit fails)
        try:
            event = await self.verification_repo.create_verification_event(
                user_id=user.id,
                profile_id=profile.id,
                threshold_id=speaker_res.threshold_id,
                decision=legacy_decision,
                similarity_score=speaker_res.similarity_score,
                applied_threshold=speaker_res.applied_threshold,
                is_match=outcome.authenticated,
                processing_time_ms=latency_ms,
                client_ip=client_ip,
                verification_mode="combined",
                speaker_decision=speaker_res.decision,
                antispoof_decision=antispoof_res.decision,
                bonafide_score=antispoof_res.bonafide_score,
                spoof_score=antispoof_res.spoof_score,
                final_decision=outcome.final_decision,
                rejection_reason=outcome.reason,
                model_identifiers=model_ids,
            )

            await self.audit_repo.create_audit_event(
                action="COMBINED_VERIFICATION_EXECUTED",
                resource_type="verification_event",
                resource_id=str(event.id),
                actor_user_id=user.id,
                changes={
                    "verification_mode": "combined",
                    "final_decision": outcome.final_decision,
                    "authenticated": outcome.authenticated,
                    "reason": outcome.reason,
                    "speaker_decision": speaker_res.decision,
                    "speaker_similarity_score": speaker_res.similarity_score,
                    "antispoof_decision": antispoof_res.decision,
                    "bonafide_score": antispoof_res.bonafide_score,
                    "spoof_score": antispoof_res.spoof_score,
                    "processing_time_ms": latency_ms,
                    "client_ip": client_ip,
                },
            )

            await self.session.commit()
            await self.session.refresh(event)
        except SQLAlchemyError as db_err:
            await self.session.rollback()
            logger.error("Combined verification audit persistence failed: %s", type(db_err).__name__)
            raise AuditPersistenceError() from db_err

        return CombinedVerificationResponse(
            verification_id=event.id,
            final_decision=outcome.final_decision,
            authenticated=outcome.authenticated,
            reason=outcome.reason,
            speaker_decision=speaker_res.decision,  # type: ignore[arg-type]
            speaker_is_match=speaker_res.is_match,
            speaker_similarity_score=speaker_res.similarity_score,
            speaker_applied_threshold=speaker_res.applied_threshold,
            speaker_threshold_version=speaker_res.threshold_version,
            speaker_status=speaker_res.status,
            antispoof_decision=antispoof_res.decision,  # type: ignore[arg-type]
            bonafide_score=antispoof_res.bonafide_score,
            spoof_score=antispoof_res.spoof_score,
            antispoof_status=antispoof_res.status,
            processing_time_ms=float(event.processing_time_ms),
            audio_duration_sec=antispoof_res.duration_sec or round(prep_result.duration_sec, 4),
            model_identifiers=model_ids,
            experimental=True,
            trained_scope=antispoof_res.trained_scope,
            replay_detection_supported=antispoof_res.replay_detection_supported,
            scope_notice=antispoof_res.scope_notice,
            audit_recorded=True,
            timestamp=event.created_at,
        )
