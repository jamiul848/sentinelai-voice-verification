"""CLI utility to generate deterministic CSV/JSON manifests for ASVspoof 2019 (Stage AS-1).

Usage examples:
    python scripts/antispoof/generate_dataset_manifest.py --track LA --dataset-dir datasets/antispoof/ASVspoof2019/LA --output-csv outputs/antispoof/la_manifest.csv
    python scripts/antispoof/generate_dataset_manifest.py --track PA --dataset-dir datasets/antispoof/ASVspoof2019/PA --output-csv outputs/antispoof/pa_manifest.csv --output-json outputs/antispoof/pa_manifest.json
"""

import argparse
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sentinelai.antispoof.exceptions import DatasetValidationError
from sentinelai.antispoof.manifest import ManifestGenerator


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic portable CSV and/or JSON manifests for ASVspoof 2019."
    )
    parser.add_argument(
        "--track",
        required=True,
        choices=["LA", "PA", "la", "pa"],
        help="ASVspoof 2019 track ('LA' or 'PA').",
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
        help="Partitions to include in the manifest (default: train dev eval).",
    )
    parser.add_argument(
        "--max-samples",
        type=int,
        default=None,
        help="Optional sample limit per partition for small-sample testing.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=None,
        help="Destination path for deterministic CSV manifest.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Destination path for deterministic JSON manifest.",
    )
    parser.add_argument(
        "--fail-on-errors",
        action="store_true",
        help="Abort without writing manifest if any validation error is detected.",
    )

    args = parser.parse_args()

    if args.output_csv is None and args.output_json is None:
        print("[ERROR] Provide at least one of --output-csv or --output-json.", file=sys.stderr)
        return 1

    if not args.dataset_dir.exists():
        print(f"[ERROR] Dataset directory does not exist: {args.dataset_dir}", file=sys.stderr)
        return 1

    generator = ManifestGenerator(
        dataset_root=args.dataset_dir,
        track=args.track,
        partitions=args.partitions,
        fail_on_errors=args.fail_on_errors,
        max_samples=args.max_samples,
    )

    try:
        rows = generator.generate(
            output_csv=args.output_csv,
            output_json=args.output_json,
        )
    except DatasetValidationError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"Generated deterministic manifest with {len(rows)} rows.")
    if args.output_csv is not None:
        print(f"  CSV : {args.output_csv}")
    if args.output_json is not None:
        print(f"  JSON: {args.output_json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
