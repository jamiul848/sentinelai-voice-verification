"""CLI utility to validate ASVspoof 2019 LA or PA dataset structure and integrity (Stage AS-1).

Usage examples:
    python scripts/antispoof/validate_dataset.py --track LA --dataset-dir datasets/antispoof/ASVspoof2019/LA
    python scripts/antispoof/validate_dataset.py --track PA --dataset-dir datasets/antispoof/ASVspoof2019/PA --output-json outputs/antispoof/pa_validation.json
"""

import argparse
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sentinelai.antispoof.validator import ASVspoofValidator


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate ASVspoof 2019 LA or PA directory, protocol, and audio integrity."
    )
    parser.add_argument(
        "--track",
        required=True,
        choices=["LA", "PA", "la", "pa"],
        help="ASVspoof 2019 track to validate ('LA' or 'PA').",
    )
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        required=True,
        help="Root directory of ASVspoof2019 or specific LA/PA track directory.",
    )
    parser.add_argument(
        "--partitions",
        nargs="+",
        default=["train", "dev", "eval"],
        choices=["train", "dev", "eval"],
        help="Partitions to validate (default: train dev eval).",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Optional sample limit per partition for quick fixture validation.",
    )
    parser.add_argument(
        "--allow-speaker-overlap",
        action="store_true",
        help="Downgrade cross-partition speaker overlap from error to warning (use only for datasets where overlap is expected).",
    )
    parser.add_argument(
        "--strict-attack-id",
        action="store_true",
        help="Reject unrecognized spoof attack IDs instead of mapping to unknown_spoof.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to save machine-readable validation report JSON.",
    )

    args = parser.parse_args()

    validator = ASVspoofValidator(
        dataset_root=args.dataset_dir,
        track=args.track,
        partitions=args.partitions,
        require_speaker_disjoint=not args.allow_speaker_overlap,
        strict_attack_id=args.strict_attack_id,
        max_samples=args.max_samples,
    )
    report = validator.validate()

    print("=" * 80)
    print(f" SENTINEL VOICE ANTI-SPOOFING VALIDATION REPORT (TRACK: {report.track})")
    print("=" * 80)
    print(f" Dataset Root : {report.dataset_root}")
    print(f" Result       : {'VALID' if report.is_valid else 'FAILED'}")
    print(f" Errors       : {len(report.errors)}")
    print(f" Warnings     : {len(report.warnings)}")
    print("-" * 80)
    for chk in report.checks:
        tag = "PASS" if chk.passed else ("FAIL" if chk.severity == "error" else "WARN")
        print(f" [{tag}] {chk.name}: {chk.message}")
    print("=" * 80)

    if args.output_json is not None:
        saved = report.save_json(args.output_json)
        print(f"Validation report written to: {saved}")

    return 0 if report.is_valid else 1


if __name__ == "__main__":
    sys.exit(main())
