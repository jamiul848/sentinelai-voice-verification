"""Unit tests for ASVspoofValidator partition, speaker, and integrity checks."""

from pathlib import Path
from typing import Callable

from sentinelai.antispoof.protocol import (
    OFFICIAL_AUDIO_DIRNAMES,
    OFFICIAL_PROTOCOL_DIRNAMES,
    OFFICIAL_PROTOCOL_FILENAMES,
)
from sentinelai.antispoof.validator import ASVspoofValidator
from tests.antispoof.conftest import write_tiny_wav


class TestASVspoofValidator:
    """Validate structural checks, leakage detection, and unreadable file detection."""

    def test_valid_la_and_pa_datasets_pass(
        self, build_asvspoof_fixture: Callable[..., Path]
    ) -> None:
        la_root = build_asvspoof_fixture(track="LA")
        la_res = ASVspoofValidator(dataset_root=la_root, track="LA").validate()
        assert la_res.is_valid
        assert len(la_res.errors) == 0

        pa_root = build_asvspoof_fixture(track="PA")
        pa_res = ASVspoofValidator(dataset_root=pa_root, track="PA").validate()
        assert pa_res.is_valid
        assert len(pa_res.errors) == 0

    def test_nonexistent_dataset_root_fails(self, tmp_path: Path) -> None:
        res = ASVspoofValidator(dataset_root=tmp_path / "does_not_exist", track="LA").validate()
        assert not res.is_valid
        assert any("does not exist" in err for err in res.errors)

    def test_cross_partition_protocol_id_overlap_fails(
        self, build_asvspoof_fixture: Callable[..., Path]
    ) -> None:
        root = build_asvspoof_fixture(track="LA")
        # Inject duplicate protocol_id LA_T_0000001 into dev protocol + matching wav
        dev_proto = (
            root
            / OFFICIAL_PROTOCOL_DIRNAMES["LA"]
            / OFFICIAL_PROTOCOL_FILENAMES["LA"]["dev"]
        )
        dev_proto.write_text(
            dev_proto.read_text(encoding="utf-8")
            + "LA_0099 LA_T_0000001 - - bonafide\n",
            encoding="utf-8",
        )
        write_tiny_wav(root / OFFICIAL_AUDIO_DIRNAMES["LA"]["dev"] / "LA_T_0000001.wav")

        res = ASVspoofValidator(dataset_root=root, track="LA").validate()
        assert not res.is_valid
        assert any("overlap detected" in err.lower() for err in res.errors)

    def test_speaker_overlap_fails_when_disjoint_required_but_warns_when_allowed(
        self, build_asvspoof_fixture: Callable[..., Path]
    ) -> None:
        root = build_asvspoof_fixture(track="LA")
        # Add speaker LA_0001 (from train) into dev with a new unique utterance ID
        dev_proto = (
            root
            / OFFICIAL_PROTOCOL_DIRNAMES["LA"]
            / OFFICIAL_PROTOCOL_FILENAMES["LA"]["dev"]
        )
        dev_proto.write_text(
            dev_proto.read_text(encoding="utf-8")
            + "LA_0001 LA_D_9999999 - - bonafide\n",
            encoding="utf-8",
        )
        write_tiny_wav(root / OFFICIAL_AUDIO_DIRNAMES["LA"]["dev"] / "LA_D_9999999.wav")

        strict_res = ASVspoofValidator(
            dataset_root=root, track="LA", require_speaker_disjoint=True
        ).validate()
        assert not strict_res.is_valid

        relaxed_res = ASVspoofValidator(
            dataset_root=root, track="LA", require_speaker_disjoint=False
        ).validate()
        assert relaxed_res.is_valid
        assert len(relaxed_res.warnings) >= 1

    def test_detects_empty_zero_byte_audio(
        self, build_asvspoof_fixture: Callable[..., Path]
    ) -> None:
        root = build_asvspoof_fixture(track="PA")
        corrupt_path = root / OFFICIAL_AUDIO_DIRNAMES["PA"]["train"] / "PA_T_0000002.wav"
        corrupt_path.write_bytes(b"")

        res = ASVspoofValidator(dataset_root=root, track="PA").validate()
        assert not res.is_valid
        assert any("unreadable or empty" in err for err in res.errors)
