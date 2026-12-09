"""Deterministic manifest generator for ASVspoof 2019 (LA and PA) datasets.

Generates portable CSV and JSON manifests containing relative dataset paths,
official protocol metadata, binary labels (0=bonafide, 1=spoof), attack
subtypes, audio header metadata, and validation status.
"""

import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Dict, List, Optional

from sentinelai.antispoof.exceptions import DatasetValidationError
from sentinelai.antispoof.inspector import ASVspoofInspector, AntiSpoofInspectionReport


PARTITION_ORDER: Dict[str, int] = {
    "train": 0,
    "dev": 1,
    "eval": 2,
}

MANIFEST_COLUMNS: List[str] = [
    "dataset",
    "subset",
    "protocol_id",
    "speaker_id",
    "audio_path",
    "original_protocol_label",
    "original_attack_id",
    "environment_id",
    "binary_label",
    "attack_subtype",
    "sample_rate",
    "channels",
    "duration_seconds",
    "validation_status",
]


@dataclass(frozen=True)
class ManifestRow:
    """Single portable row in an anti-spoofing dataset manifest."""

    dataset: str
    subset: str
    protocol_id: str
    speaker_id: str
    audio_path: str
    original_protocol_label: str
    original_attack_id: str
    environment_id: str
    binary_label: int
    attack_subtype: str
    sample_rate: Optional[int]
    channels: Optional[int]
    duration_seconds: Optional[float]
    validation_status: str


class ManifestGenerator:
    """Generates deterministic, portable CSV and JSON dataset manifests."""

    def __init__(
        self,
        dataset_root: Path,
        track: str,
        partitions: Optional[List[str]] = None,
        expected_sample_rate: int = 16000,
        expected_channels: int = 1,
        strict_attack_id: bool = False,
        fail_on_errors: bool = False,
        max_samples: Optional[int] = None,
    ) -> None:
        self.inspector = ASVspoofInspector(
            dataset_root=dataset_root,
            track=track,
            partitions=partitions,
            expected_sample_rate=expected_sample_rate,
            expected_channels=expected_channels,
            strict_attack_id=strict_attack_id,
            max_samples=max_samples,
        )
        self.fail_on_errors = fail_on_errors

    def build_rows(self) -> List[ManifestRow]:
        """Inspect dataset and produce deterministically sorted ManifestRow list."""
        report: AntiSpoofInspectionReport = self.inspector.inspect()
        if self.fail_on_errors and report.has_errors:
            raise DatasetValidationError(
                f"Cannot generate manifest for {report.dataset}: inspection reported validation errors."
            )

        dataset_id = report.dataset
        rows = [
            ManifestRow(
                dataset=dataset_id,
                subset=entry.partition,
                protocol_id=entry.protocol_id,
                speaker_id=entry.speaker_id,
                audio_path=entry.relative_audio_path,
                original_protocol_label=entry.original_protocol_label,
                original_attack_id=entry.original_attack_id,
                environment_id=entry.environment_id,
                binary_label=entry.binary_label,
                attack_subtype=entry.attack_subtype,
                sample_rate=entry.sample_rate,
                channels=entry.channels,
                duration_seconds=entry.duration_seconds,
                validation_status=entry.validation_status,
            )
            for entry in report.inspected_entries
        ]

        # Deterministic sort: canonical partition order, then protocol_id, then audio_path
        rows.sort(
            key=lambda r: (
                PARTITION_ORDER.get(r.subset, 99),
                r.subset,
                r.protocol_id,
                r.audio_path,
            )
        )
        return rows

    def write_csv(self, rows: List[ManifestRow], output_csv: Path) -> Path:
        """Write manifest rows deterministically to CSV."""
        out = Path(output_csv)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow(asdict(row))
        return out

    def write_json(self, rows: List[ManifestRow], output_json: Path) -> Path:
        """Write manifest rows deterministically to JSON."""
        out = Path(output_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "dataset": self.inspector.track,
            "dataset_id": f"asvspoof2019_{self.inspector.track.lower()}",
            "record_count": len(rows),
            "columns": MANIFEST_COLUMNS,
            "records": [asdict(row) for row in rows],
        }
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        return out

    def generate(
        self,
        output_csv: Optional[Path] = None,
        output_json: Optional[Path] = None,
    ) -> List[ManifestRow]:
        """Build manifest rows and write requested CSV and/or JSON artifacts."""
        rows = self.build_rows()
        if output_csv is not None:
            self.write_csv(rows, output_csv)
        if output_json is not None:
            self.write_json(rows, output_json)
        return rows
