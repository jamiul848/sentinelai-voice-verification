"""Unit tests for ASVspoof 2019 LA and PA protocol parsing."""

from pathlib import Path

from sentinelai.antispoof.labels import AttackSubtype
from sentinelai.antispoof.protocol import parse_asvspoof2019_protocol


class TestProtocolParser:
    """Test protocol parsing, malformed lines, duplicates, and unknown keys."""

    def test_parse_valid_la_protocol(self, tmp_path: Path) -> None:
        proto = tmp_path / "ASVspoof2019.LA.cm.train.trn.txt"
        # Note: deliberately name a spoof utterance without attack hints in filename
        proto.write_text(
            "LA_0079 utterance_001 - - bonafide\n"
            "LA_0079 utterance_002 - A01 spoof\n"
            "LA_0080 utterance_003 - A05 spoof\n",
            encoding="utf-8",
        )

        res = parse_asvspoof2019_protocol(proto, track="LA", partition="train")
        assert not res.has_errors
        assert len(res.records) == 3
        assert res.records[0].binary_label == 0
        assert res.records[0].attack_subtype == AttackSubtype.BONAFIDE
        assert res.records[1].binary_label == 1
        assert res.records[1].attack_subtype == AttackSubtype.TTS
        assert res.records[1].original_attack_id == "A01"
        assert res.records[2].attack_subtype == AttackSubtype.VOICE_CONVERSION

    def test_parse_valid_pa_protocol(self, tmp_path: Path) -> None:
        proto = tmp_path / "ASVspoof2019.PA.cm.dev.trl.txt"
        proto.write_text(
            "PA_0010 PA_D_0001 aaa - bonafide\n"
            "PA_0011 PA_D_0002 cba AC spoof\n",
            encoding="utf-8",
        )

        res = parse_asvspoof2019_protocol(proto, track="PA", partition="dev")
        assert not res.has_errors
        assert len(res.records) == 2
        assert res.records[0].environment_id == "aaa"
        assert res.records[1].attack_subtype == AttackSubtype.REPLAY
        assert res.records[1].original_attack_id == "AC"

    def test_detects_malformed_and_swapped_column_rows(self, tmp_path: Path) -> None:
        proto = tmp_path / "malformed.txt"
        proto.write_text(
            "LA_0001 LA_T_0001 - - bonafide\n"
            "ONLY_THREE_TOKENS LA_T_0002 spoof\n"
            "LA_0001 bonafide LA_T_0003 - -\n"  # swapped columns
            "LA_0002 LA_T_0004 - A01 fake_class\n",
            encoding="utf-8",
        )

        res = parse_asvspoof2019_protocol(proto, track="LA", partition="train")
        assert res.has_errors
        assert len(res.records) == 1
        assert len(res.malformed_rows) == 1
        assert res.malformed_rows[0].line_number == 2
        assert len(res.unknown_label_rows) == 2
        assert "Column order mismatch" in res.unknown_label_rows[0].reason
        assert "Unknown ground-truth key" in res.unknown_label_rows[1].reason

    def test_detects_duplicate_protocol_ids(self, tmp_path: Path) -> None:
        proto = tmp_path / "dups.txt"
        proto.write_text(
            "LA_0001 LA_T_0001 - - bonafide\n"
            "LA_0001 LA_T_0001 - A01 spoof\n",
            encoding="utf-8",
        )

        res = parse_asvspoof2019_protocol(proto, track="LA", partition="train")
        assert res.has_errors
        assert len(res.duplicate_ids) == 1
        dup = res.duplicate_ids[0]
        assert dup.protocol_id == "LA_T_0001"
        assert dup.first_line_number == 1
        assert dup.duplicate_line_number == 2
