"""CLI execution and exit-code tests for Stage AS-1 antispoof scripts."""

from pathlib import Path
import subprocess
import sys
from typing import Callable

from sentinelai.antispoof.protocol import OFFICIAL_AUDIO_DIRNAMES


class TestAntiSpoofCLI:
    """Verify CLI scripts return proper exit codes and support small-sample mode."""

    def test_inspect_cli_pass_and_fail_exit_codes(
        self, build_asvspoof_fixture: Callable[..., Path], tmp_path: Path
    ) -> None:
        root = build_asvspoof_fixture(track="LA")
        out_json = tmp_path / "inspect_report.json"

        # Valid small-sample inspection should exit 0
        res_ok = subprocess.run(
            [
                sys.executable,
                "scripts/antispoof/inspect_asvspoof.py",
                "--track",
                "LA",
                "--dataset-dir",
                str(root),
                "--max-samples",
                "1",
                "--output-json",
                str(out_json),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_ok.returncode == 0
        assert out_json.exists()

        # Remove audio file -> full inspection must return non-zero exit code
        (root / OFFICIAL_AUDIO_DIRNAMES["LA"]["train"] / "LA_T_0000001.wav").unlink()
        res_fail = subprocess.run(
            [
                sys.executable,
                "scripts/antispoof/inspect_asvspoof.py",
                "--track",
                "LA",
                "--dataset-dir",
                str(root),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_fail.returncode != 0

    def test_validate_and_manifest_cli(
        self, build_asvspoof_fixture: Callable[..., Path], tmp_path: Path
    ) -> None:
        root = build_asvspoof_fixture(track="PA")
        manifest_csv = tmp_path / "pa_manifest.csv"

        val_ok = subprocess.run(
            [
                sys.executable,
                "scripts/antispoof/validate_dataset.py",
                "--track",
                "PA",
                "--dataset-dir",
                str(root),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert val_ok.returncode == 0

        man_ok = subprocess.run(
            [
                sys.executable,
                "scripts/antispoof/generate_dataset_manifest.py",
                "--track",
                "PA",
                "--dataset-dir",
                str(root),
                "--output-csv",
                str(manifest_csv),
                "--fail-on-errors",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert man_ok.returncode == 0
        assert manifest_csv.exists()
