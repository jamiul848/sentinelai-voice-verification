"""Unit tests for ASVspoofInspector across LA, PA, missing audio, and small-sample mode."""

from pathlib import Path
from typing import Callable

from sentinelai.antispoof.inspector import ASVspoofInspector
from sentinelai.antispoof.protocol import OFFICIAL_AUDIO_DIRNAMES
from tests.antispoof.conftest import write_tiny_wav


class TestASVspoofInspector:
    """Verify inspection of synthetic LA and PA datasets without real audio training data."""

    def test_inspect_la_clean_dataset(self, build_asvspoof_fixture: Callable[..., Path]) -> None:
        root = build_asvspoof_fixture(track="LA")
        inspector = ASVspoofInspector(dataset_root=root, track="LA")
        report = inspector.inspect()

        assert not report.has_errors
        assert report.dataset == "asvspoof2019_la"
        assert report.partitions["train"].bonafide_count == 1
        assert report.partitions["train"].spoof_count == 2
        assert report.partitions["train"].attack_subtype_counts == {
            "bonafide": 1,
            "tts": 1,
            "voice_conversion": 1,
        }
        assert report.partitions["eval"].sample_rate_distribution == {"16000": 3}

    def test_inspect_pa_clean_dataset(self, build_asvspoof_fixture: Callable[..., Path]) -> None:
        root = build_asvspoof_fixture(track="PA")
        inspector = ASVspoofInspector(dataset_root=root, track="PA")
        report = inspector.inspect()

        assert not report.has_errors
        assert report.dataset == "asvspoof2019_pa"
        assert report.partitions["train"].attack_subtype_counts == {
            "bonafide": 1,
            "replay": 1,
        }
        assert report.partitions["eval"].bonafide_count == 1
        assert report.partitions["eval"].spoof_count == 1

    def test_detects_missing_and_unreferenced_audio(
        self, build_asvspoof_fixture: Callable[..., Path]
    ) -> None:
        root = build_asvspoof_fixture(track="LA")
        # Remove one audio file and add an orphan audio file
        target = root / OFFICIAL_AUDIO_DIRNAMES["LA"]["train"] / "LA_T_0000002.wav"
        target.unlink()
        orphan = root / OFFICIAL_AUDIO_DIRNAMES["LA"]["train"] / "ORPHAN_999.wav"
        write_tiny_wav(orphan)

        inspector = ASVspoofInspector(dataset_root=root, track="LA")
        report = inspector.inspect()

        assert report.has_errors
        train_p = report.partitions["train"]
        assert len(train_p.missing_audio_files) == 1
        assert train_p.missing_audio_files[0]["protocol_id"] == "LA_T_0000002"
        assert "ORPHAN_999.wav" in train_p.unreferenced_audio_files

    def test_small_sample_inspection_mode(
        self, build_asvspoof_fixture: Callable[..., Path]
    ) -> None:
        root = build_asvspoof_fixture(track="LA")
        inspector = ASVspoofInspector(dataset_root=root, track="LA", max_samples=1)
        report = inspector.inspect()

        assert not report.has_errors
        # Each partition inspects at most 1 sample while reporting total protocol row count
        assert report.partitions["train"].total_protocol_entries == 3
        assert (
            report.partitions["train"].bonafide_count
            + report.partitions["train"].spoof_count
            == 1
        )
        assert len(report.inspected_entries) == 3  # 1 sample * 3 partitions
