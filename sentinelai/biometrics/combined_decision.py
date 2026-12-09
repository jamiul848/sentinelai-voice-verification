"""Explicit fail-closed decision engine combining ECAPA-TDNN and LCNN anti-spoofing."""

from dataclasses import dataclass
from typing import Literal, Optional


FinalDecisionType = Literal["ACCEPT", "REJECT"]
RejectionReasonType = Literal[
    "ALL_CHECKS_PASSED",
    "SPEAKER_MISMATCH",
    "SPOOF_DETECTED",
    "BOTH_CHECKS_FAILED",
    "SERVICE_UNAVAILABLE",
]
SubsystemStatusType = Literal["COMPLETED", "UNAVAILABLE", "TIMEOUT", "ERROR"]


@dataclass(frozen=True)
class CombinedDecisionOutcome:
    """Deterministic output from combining speaker verification and anti-spoofing."""

    final_decision: FinalDecisionType
    authenticated: bool
    reason: RejectionReasonType


def evaluate_combined_decision(
    speaker_status: SubsystemStatusType,
    speaker_is_match: Optional[bool],
    antispoof_status: SubsystemStatusType,
    antispoof_is_spoof: Optional[bool],
) -> CombinedDecisionOutcome:
    """Apply fail-closed combined authentication decision policy.

    Policy table:
        - ECAPA Match + LCNN Bona fide (both COMPLETED) -> ACCEPT
        - ECAPA Match + LCNN Spoof                      -> REJECT (SPOOF_DETECTED)
        - ECAPA No match + LCNN Bona fide               -> REJECT (SPEAKER_MISMATCH)
        - ECAPA No match + LCNN Spoof                   -> REJECT (BOTH_CHECKS_FAILED)
        - Either model unavailable / timeout / error / missing result
                                                        -> REJECT (SERVICE_UNAVAILABLE)
    """
    if (
        speaker_status != "COMPLETED"
        or speaker_is_match is None
        or antispoof_status != "COMPLETED"
        or antispoof_is_spoof is None
    ):
        return CombinedDecisionOutcome(
            final_decision="REJECT",
            authenticated=False,
            reason="SERVICE_UNAVAILABLE",
        )

    if speaker_is_match and not antispoof_is_spoof:
        return CombinedDecisionOutcome(
            final_decision="ACCEPT",
            authenticated=True,
            reason="ALL_CHECKS_PASSED",
        )

    if not speaker_is_match and antispoof_is_spoof:
        return CombinedDecisionOutcome(
            final_decision="REJECT",
            authenticated=False,
            reason="BOTH_CHECKS_FAILED",
        )

    if not speaker_is_match:
        return CombinedDecisionOutcome(
            final_decision="REJECT",
            authenticated=False,
            reason="SPEAKER_MISMATCH",
        )

    return CombinedDecisionOutcome(
        final_decision="REJECT",
        authenticated=False,
        reason="SPOOF_DETECTED",
    )
