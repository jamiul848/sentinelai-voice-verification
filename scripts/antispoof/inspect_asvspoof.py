"""CLI utility to inspect ASVspoof 2019 LA or PA datasets (Stage AS-1).

Usage examples:
    python scripts/antispoof/inspect_asvspoof.py --track LA --dataset-dir datasets/antispoof/ASVspoof2019/LA
    python scripts/antispoof/inspect_asvspoof.py --track LA --dataset-dir datasets/antispoof/ASVspoof2019/LA --max-samples 20 --output-json outputs/antispoof/la_inspect.json
    python scripts/antispoof/inspect_asvspoof.py --track PA --dataset-dir datasets/antispoof/ASVspoof2019/PA --partitions train dev
"""

import argparse
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sentinelai.antispoof.inspector import ASVspoofInspector, AntiSpoofInspectionReport


def print_inspection_report(report: AntiSpoofInspectionReport) -> None:
    """Print clear human-readable dataset inspection summary."""
    print("=" * 80)
    print(f" SENTINEL VOICE ANTI-SPOOFING DATASET INSPECTOR (TRACK: {report.track})")
    print("=" * 80)
    print(f" Dataset ID            : {report.dataset}")
    print(f" Dataset Root          : {report.dataset_root}")
    print(f" Max Samples / Split   : {report.max_samples_per_partition or 'ALL'}")
    print(f" Overall Status        : {'FAIL' if report.has_errors else 'PASS'}")
    print("-" * 80)

    for part_name, p in report.partitions.items():
        print(f" [{part_name.upper()}]")
        print(f"   Protocol File       : {p.protocol_path} (exists={p.protocol_exists})")
        print(f"   Audio Directory     : {p.audio_dir} (exists={p.audio_dir_exists})")
        print(f"   Protocol Rows       : {p.total_protocol_entries} total, {p.valid_parsed_entries} valid")
        print(f"   Binary Counts       : bonafide={p.bonafide_count}, spoof={p.spoof_count}")
        print(f"   Attack Subtypes     : {p.attack_subtype_counts}")
        print(f"   Unique Speakers     : {p.unique_speakers}")
        print(f"   Total Duration (s)  : {p.total_duration_seconds:.2f}")
        print(f"   Sample Rates        : {p.sample_rate_distribution}")
        print(f"   Channels            : {p.channel_distribution}")
        print(f"   Audio Formats       : {p.format_distribution}")
        print(
            f"   Issues              : missing={len(p.missing_audio_files)}, "
            f"unreadable={len(p.unreadable_audio_files)}, "
            f"malformed={len(p.malformed_protocol_rows)}, "
            f"unknown_labels={len(p.unknown_label_rows)}, "
            f"duplicates={len(p.duplicate_protocol_ids)}, "
            f"unexpected_fmt={len(p.unexpected_format_files)}, "
            f"unreferenced={len(p.unreferenced_audio_files)}"
        )
        for warning in p.warnings[:5]:
            print(f"   Warning             : {warning}")
        print()

    if report.cross_partition_duplicate_protocol_ids:
        print(f" [!] Cross-partition duplicate protocol IDs: {report.cross_partition_duplicate_protocol_ids}")
    if report.speaker_overlap_across_partitions:
        print(
            " [!] Speaker overlap across partitions: "
            f"{ {k: len(v) for k, v in report.speaker_overlap_across_partitions.items()} }"
        )
    print("=" * 80)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect ASVspoof 2019 LA or PA datasets without modifying audio."
    )
    parser.add_argument(
        "--track",
        required=True,
        choices=["LA", "PA", "la", "pa"],
        help="ASVspoof 2019 track to inspect ('LA' or 'PA').",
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
        help="Partitions to inspect (default: train dev eval).",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Optional sample limit per partition for small-sample inspection.",
    )
    parser.add_argument(
        "--expected-sample-rate",
        type=int,
        default=16000,
        help="Expected audio sample rate in Hz (default: 16000).",
    )
    parser.add_argument(
        "--strict-attack-id",
        action="store_true",
        help="Treat unrecognized attack/system IDs as validation errors instead of unknown_spoof warnings.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to save machine-readable JSON inspection summary.",
    )

    args = parser.parse_args()

    if not args.dataset_dir.exists():
        print(f"[ERROR] Dataset directory does not exist: {args.dataset_dir}", file=sys.stderr)
        return 1

    inspector = ASVspoofInspector(
        dataset_root=args.dataset_dir,
        track=args.track,
        partitions=args.partitions,
        expected_sample_rate=args.expected_sample_rate,
        strict_attack_id=args.strict_attack_id,
        max_samples=args.max_samples,
    )
    report = inspector.inspect()
    print_inspection_report(report)

    if args.output_json is not None:
        saved = report.save_json(args.output_json)
        print(f"Machine-readable summary written to: {saved}")

    return 1 if report.has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
