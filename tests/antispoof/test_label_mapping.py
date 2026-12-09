"""Unit tests for binary classification labels, attack subtypes, and unknown label handling."""

import pytest

from sentinelai.antispoof.exceptions import UnknownLabelError
from sentinelai.antispoof.labels import (
    ASVSPOOF2019_LA_SYSTEM_SUBTYPES,
    ASVSPOOF2019_PA_ATTACK_IDS,
    AttackSubtype,
    BinaryClass,
    map_protocol_label,
)


class TestLabelMapping:
    """Verify strict and deterministic protocol label mapping rules."""

    def test_bonafide_mapping(self) -> None:
        res_la = map_protocol_label("LA", "bonafide", "-")
        assert res_la.binary_label == int(BinaryClass.BONAFIDE)
        assert res_la.binary_label == 0
        assert res_la.attack_subtype == AttackSubtype.BONAFIDE
        assert res_la.original_protocol_label == "bonafide"
        assert res_la.warning is None

        res_pa = map_protocol_label("PA", "bonafide", "-")
        assert res_pa.binary_label == 0
        assert res_pa.attack_subtype == AttackSubtype.BONAFIDE

    def test_la_tts_and_vc_mappings(self) -> None:
        # All official A01-A19 systems covered
        assert len(ASVSPOOF2019_LA_SYSTEM_SUBTYPES) == 19

        tts_res = map_protocol_label("LA", "spoof", "A01")
        assert tts_res.binary_label == 1
        assert tts_res.attack_subtype == AttackSubtype.TTS
        assert tts_res.original_attack_id == "A01"

        vc_res = map_protocol_label("LA", "spoof", "A05")
        assert vc_res.binary_label == 1
        assert vc_res.attack_subtype == AttackSubtype.VOICE_CONVERSION

        hybrid_res = map_protocol_label("LA", "spoof", "A14")
        assert hybrid_res.binary_label == 1
        assert hybrid_res.attack_subtype == AttackSubtype.VOICE_CONVERSION
        assert hybrid_res.original_attack_id == "A14"

    def test_pa_replay_mappings(self) -> None:
        assert len(ASVSPOOF2019_PA_ATTACK_IDS) == 9
        pa_res = map_protocol_label("PA", "spoof", "AB")
        assert pa_res.binary_label == 1
        assert pa_res.attack_subtype == AttackSubtype.REPLAY
        assert pa_res.original_attack_id == "AB"

    def test_unknown_binary_key_raises(self) -> None:
        with pytest.raises(UnknownLabelError, match="Unknown protocol key"):
            map_protocol_label("LA", "synthetic_fake", "A01")

    def test_unknown_spoof_attack_id_warning_vs_strict(self) -> None:
        # Non-strict mode assigns unknown_spoof AND preserves original_attack_id + emits warning
        res = map_protocol_label("LA", "spoof", "A99", strict_attack_id=False)
        assert res.binary_label == 1
        assert res.attack_subtype == AttackSubtype.UNKNOWN_SPOOF
        assert res.original_attack_id == "A99"
        assert res.is_known_attack_id is False
        assert res.warning is not None

        # Strict mode rejects unrecognized system/attack IDs explicitly
        with pytest.raises(UnknownLabelError, match="A99"):
            map_protocol_label("LA", "spoof", "A99", strict_attack_id=True)

        with pytest.raises(UnknownLabelError, match="ZZ"):
            map_protocol_label("PA", "spoof", "ZZ", strict_attack_id=True)

    def test_bonafide_with_unexpected_attack_id_warns(self) -> None:
        res = map_protocol_label("LA", "bonafide", "A01")
        assert res.binary_label == 0
        assert res.attack_subtype == AttackSubtype.BONAFIDE
        assert res.warning is not None
