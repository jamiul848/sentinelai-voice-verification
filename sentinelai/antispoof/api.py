"""FastAPI router for independent LCNN speech anti-spoofing checks."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from sentinelai.antispoof.exceptions import (
    AntiSpoofAudioError,
    AntiSpoofInferenceError,
    AntiSpoofModelLoadError,
    AntiSpoofModelNotFoundError,
    AntiSpoofPayloadTooLargeError,
    AntiSpoofTimeoutError,
)
from sentinelai.antispoof.schemas import AntiSpoofCheckResponse, AntiSpoofHealthResponse
from sentinelai.antispoof.service import AntiSpoofInferenceService
from sentinelai.auth.dependencies import require_authenticated_user
from sentinelai.database.models.user import User
from sentinelai.security.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)

HTTP_413_PAYLOAD_TOO_LARGE = (
    status.HTTP_413_CONTENT_TOO_LARGE if hasattr(status, "HTTP_413_CONTENT_TOO_LARGE") else 413
)

router = APIRouter(prefix="/api/v1/antispoof", tags=["Anti-Spoofing"])

_antispoof_service: AntiSpoofInferenceService | None = None


def get_antispoof_service() -> AntiSpoofInferenceService:
    """Dependency provider returning the AntiSpoofInferenceService."""
    global _antispoof_service
    if _antispoof_service is None:
        _antispoof_service = AntiSpoofInferenceService()
    return _antispoof_service


@router.get(
    "/health",
    response_model=AntiSpoofHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Anti-Spoofing Service Readiness",
    description="Inspect LCNN checkpoint and normalization file availability without forcing model loading.",
)
async def antispoof_health(
    service: AntiSpoofInferenceService = Depends(get_antispoof_service),
) -> AntiSpoofHealthResponse:
    """Return non-loading diagnostic status for the LCNN anti-spoofing subsystem."""
    return service.get_health()


@router.post(
    "/check",
    response_model=AntiSpoofCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Check Audio for Speech Spoofing (Preliminary LA LCNN)",
    description=(
        "Analyze a 16 kHz WAV or FLAC recording using the preliminary ASVspoof 2019 LA-trained "
        "LFCC + LCNN model (0 = bona fide, 1 = spoof). Independent from speaker verification profiles."
    ),
    dependencies=[Depends(RateLimiter("verification", key_type="user"))],
)
async def check_antispoof(
    file: UploadFile = File(..., description="Audio recording (WAV or FLAC, up to 10 MB)"),
    current_user: User = Depends(require_authenticated_user),
    service: AntiSpoofInferenceService = Depends(get_antispoof_service),
) -> AntiSpoofCheckResponse:
    """Run independent LFCC + LCNN anti-spoofing inference on uploaded WAV/FLAC audio."""
    _ = current_user  # Verified active caller required; voice profiles are not accessed or modified
    try:
        return await service.check_audio(file)
    except AntiSpoofModelNotFoundError as exc:
        logger.error("Anti-spoofing model artifacts unavailable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Anti-spoofing service is temporarily unavailable.",
        ) from exc
    except AntiSpoofModelLoadError as exc:
        logger.error("Anti-spoofing model failed to load: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Anti-spoofing service is temporarily unavailable.",
        ) from exc
    except AntiSpoofPayloadTooLargeError as exc:
        raise HTTPException(
            status_code=HTTP_413_PAYLOAD_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except AntiSpoofAudioError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except AntiSpoofTimeoutError as exc:
        logger.error("Anti-spoofing inference timed out: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Anti-spoofing inference timed out. Please try again.",
        ) from exc
    except AntiSpoofInferenceError as exc:
        logger.error("Anti-spoofing inference error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Anti-spoofing inference failed due to an internal error.",
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during anti-spoofing check: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Anti-spoofing inference failed due to an internal error.",
        ) from exc
