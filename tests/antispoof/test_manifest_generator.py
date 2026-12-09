"""Unit tests for deterministic portable manifest generation and YAML config."""

import csv
import json
from pathlib import Path
from typing import Callable

from sentinelai.antispoof.config import load_antispoof_config
from sentinelai.antispoof.manifest import MANIFEST_COLUMNS, ManifestGenerator


class TestManifestGenerator:
    """Verify CSV/JSON manifests, relative paths, and byte-level determinism."""

    def test_load_project_yaml_config(self) -> None:
        cfg_path = Path("configs/antispoof/asvspoof2019.yaml")
        assert cfg_path.exists()
        cfg = load_antispoof_config(cfg_path)
        assert cfg.dataset_name == "ASVspoof2019"
        assert cfg.expected_sample_rate == 16000
        assert cfg.binary_label_map == {"bonafide": 0, "spoof": 1}
        assert "LA" in cfg.tracks
        assert "PA" in cfg.tracks
        assert cfg.reproducibility.seed == 42

    def test_generate_csv_and_json_manifests_relative_paths(
        self, build_asvspoof_fixture: Callable[..., Path], tmp_path: Path
    ) -> None:
        root = build_asvspoof_fixture(track="LA")
        out_csv = tmp_path / "manifests" / "la.csv"
        out_json = tmp_path / "manifests" / "la.json"

        gen = ManifestGenerator(dataset_root=root, track="LA", fail_on_errors=True)
        rows = gen.generate(output_csv=out_csv, output_json=out_json)

        assert len(rows) == 8
        assert out_csv.exists()
        assert out_json.exists()

        with open(out_csv, "r", encoding="utf-8", newline="") as handle:
            reader = list(csv.DictReader(handle))
            assert list(reader[0].keys()) == MANIFEST_COLUMNS
            for item in reader:
                assert not Path(item["audio_path"]).is_absolute()
                assert "C:" not in item["audio_path"]
                assert "E:" not in item["audio_path"]
                assert item["validation_status"] == "valid"

        payload = json.loads(out_json.read_text(encoding="utf-8"))
        assert payload["record_count"] == 8
        assert payload["dataset_id"] == "asvspoof2019_la"
        assert [r["subset"] for r in payload["records"]] == [
            "train",
            "train",
            "train",
            "dev",
            "dev",
            "eval",
            "eval",
            "eval",
        ]

    def test_manifest_generation_is_byte_deterministic(
        self, build_asvspoof_fixture: Callable[..., Path], tmp_path: Path
    ) -> None:
        root = build_asvspoof_fixture(track="PA")
        csv1 = tmp_path / "run1.csv"
        csv2 = tmp_path / "run2.csv"
        json1 = tmp_path / "run1.json"
        json2 = tmp_path / "run2.json"

        gen1 = ManifestGenerator(dataset_root=root, track="PA")
        gen1.generate(output_csv=csv1, output_json=json1)

        gen2 = ManifestGenerator(dataset_root=root, track="PA")
        gen2.generate(output_csv=csv2, output_json=json2)

        assert csv1.read_bytes() == csv2.read_bytes()
        assert json1.read_bytes() == json2.read_bytes()
