"""Unit tests for the fail-closed Combined Decision Engine (Phase 2B)."""

import pytest

from sentinelai.biometrics.combined_decision import evaluate_combined_decision


class TestCombinedDecisionEngine:
    """Verify all 9 required decision combinations and fail-closed invariants."""

    def test_match_plus_bonafide_accepts(self) -> None:
        res = evaluate_combined_decision(
            speaker_status="COMPLETED",
            speaker_is_match=True,
            antispoof_status="COMPLETED",
            antispoof_is_spoof=False,
        )
        assert res.final_decision == "ACCEPT"
        assert res.authenticated is True
        assert res.reason == "ALL_CHECKS_PASSED"

    def test_match_plus_spoof_rejects(self) -> None:
        res = evaluate_combined_decision(
            speaker_status="COMPLETED",
            speaker_is_match=True,
            antispoof_status="COMPLETED",
            antispoof_is_spoof=True,
        )
        assert res.final_decision == "REJECT"
        assert res.authenticated is False
        assert res.reason == "SPOOF_DETECTED"

    def test_nomatch_plus_bonafide_rejects(self) -> None:
        res = evaluate_combined_decision(
            speaker_status="COMPLETED",
            speaker_is_match=False,
            antispoof_status="COMPLETED",
            antispoof_is_spoof=False,
        )
        assert res.final_decision == "REJECT"
        assert res.authenticated is False
        assert res.reason == "SPEAKER_MISMATCH"

    def test_nomatch_plus_spoof_rejects(self) -> None:
        res = evaluate_combined_decision(
            speaker_status="COMPLETED",
            speaker_is_match=False,
            antispoof_status="COMPLETED",
            antispoof_is_spoof=True,
        )
        assert res.final_decision == "REJECT"
        assert res.authenticated is False
        assert res.reason == "BOTH_CHECKS_FAILED"

    @pytest.mark.parametrize(
        "speaker_status,speaker_match,antispoof_status,antispoof_spoof",
        [
            ("UNAVAILABLE", None, "COMPLETED", False),   # ECAPA unavailable
            ("COMPLETED", True, "UNAVAILABLE", None),    # LCNN unavailable
            ("TIMEOUT", None, "COMPLETED", False),       # ECAPA timeout
            ("COMPLETED", True, "TIMEOUT", None),        # LCNN timeout
            ("ERROR", True, "COMPLETED", False),         # ECAPA error even with flag
            ("COMPLETED", None, "COMPLETED", False),     # Missing speaker boolean
            ("COMPLETED", True, "COMPLETED", None),      # Missing antispoof boolean
        ],
    )
    def test_unavailable_timeout_or_missing_fails_closed(
        self,
        speaker_status,
        speaker_match,
        antispoof_status,
        antispoof_spoof,
    ) -> None:
        res = evaluate_combined_decision(
            speaker_status=speaker_status,
            speaker_is_match=speaker_match,
            antispoof_status=antispoof_status,
            antispoof_is_spoof=antispoof_spoof,
        )
        assert res.final_decision == "REJECT"
        assert res.authenticated is False
        assert res.reason == "SERVICE_UNAVAILABLE"
