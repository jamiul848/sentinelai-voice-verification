"""Dataset validation utility for ASVspoof 2019 (LA and PA) datasets.

Performs structured pass/fail validation across directory presence, protocol
readability, parsing integrity, identifier uniqueness, partition separation,
and audio readability without modifying any dataset files.
"""

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from sentinelai.antispoof.inspector import ASVspoofInspector, AntiSpoofInspectionReport
from sentinelai.antispoof.labels import normalize_track


VALID_ASVSPOOF_PARTITIONS = ("train", "dev", "eval")


@dataclass
class ValidationCheck:
    """Single actionable validation check result."""

    name: str
    passed: bool
    severity: str  # "error" or "warning"
    message: str
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DatasetValidationReport:
    """Aggregated dataset validation report with clear pass/fail diagnostics."""

    dataset: str
    track: str
    dataset_root: str
    is_valid: bool
    checks: List[ValidationCheck] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    inspection_summary: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validation report to a JSON-compatible dictionary."""
        return {
            "dataset": self.dataset,
            "track": self.track,
            "dataset_root": self.dataset_root,
            "is_valid": self.is_valid,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "checks": [asdict(c) for c in self.checks],
            "inspection_summary": self.inspection_summary,
        }

    def save_json(self, output_path: Path) -> Path:
        """Write validation report as formatted JSON."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        return out


class ASVspoofValidator:
    """Validates structural integrity and protocol compliance of ASVspoof 2019."""

    def __init__(
        self,
        dataset_root: Path,
        track: str,
        partitions: Optional[List[str]] = None,
        expected_sample_rate: int = 16000,
        expected_channels: int = 1,
        require_speaker_disjoint: bool = True,
        strict_attack_id: bool = False,
        max_samples: Optional[int] = None,
    ) -> None:
        self.dataset_root = Path(dataset_root)
        self.track = normalize_track(track)
        self.partitions = list(partitions) if partitions else list(VALID_ASVSPOOF_PARTITIONS)
        self.expected_sample_rate = expected_sample_rate
        self.expected_channels = expected_channels
        self.require_speaker_disjoint = require_speaker_disjoint
        self.strict_attack_id = strict_attack_id
        self.max_samples = max_samples

    def validate(self) -> DatasetValidationReport:
        """Execute all structural, protocol, partition, and audio validation checks."""
        dataset_id = f"asvspoof2019_{self.track.lower()}"
        checks: List[ValidationCheck] = []
        errors: List[str] = []
        warnings: List[str] = []

        def record_check(check: ValidationCheck) -> None:
            checks.append(check)
            if not check.passed:
                if check.severity == "error":
                    errors.append(check.message)
                else:
                    warnings.append(check.message)

        # 1. Partition name validation
        invalid_parts = [p for p in self.partitions if p not in VALID_ASVSPOOF_PARTITIONS]
        record_check(
            ValidationCheck(
                name="partition_names_valid",
                passed=not invalid_parts,
                severity="error",
                message=(
                    f"All requested partitions {self.partitions} are valid."
                    if not invalid_parts
                    else f"Invalid partition names: {invalid_parts}. Expected subset of {VALID_ASVSPOOF_PARTITIONS}."
                ),
                details={"partitions": self.partitions, "invalid": invalid_parts},
            )
        )
        if invalid_parts:
            return DatasetValidationReport(
                dataset=dataset_id,
                track=self.track,
                dataset_root=str(self.dataset_root),
                is_valid=False,
                checks=checks,
                errors=errors,
                warnings=warnings,
            )

        # 2. Dataset root directory exists
        root_exists = self.dataset_root.exists() and self.dataset_root.is_dir()
        record_check(
            ValidationCheck(
                name="dataset_root_exists",
                passed=root_exists,
                severity="error",
                message=(
                    f"Dataset root exists: {self.dataset_root}"
                    if root_exists
                    else f"Dataset root directory does not exist: {self.dataset_root}"
                ),
            )
        )
        if not root_exists:
            return DatasetValidationReport(
                dataset=dataset_id,
                track=self.track,
                dataset_root=str(self.dataset_root),
                is_valid=False,
                checks=checks,
                errors=errors,
                warnings=warnings,
            )

        # Run deep inspection via ASVspoofInspector
        inspector = ASVspoofInspector(
            dataset_root=self.dataset_root,
            track=self.track,
            partitions=self.partitions,
            expected_sample_rate=self.expected_sample_rate,
            expected_channels=self.expected_channels,
            strict_attack_id=self.strict_attack_id,
            max_samples=self.max_samples,
        )
        track_root = inspector.resolve_track_root()

        # Check protocol readability before running full inspect
        for part in self.partitions:
            proto_path = inspector.resolve_protocol_path(track_root, part)
            audio_dir = inspector.resolve_audio_dir(track_root, part)

            proto_ok = proto_path.exists() and proto_path.is_file()
            proto_readable = False
            if proto_ok:
                try:
                    with open(proto_path, "r", encoding="utf-8") as f:
                        f.read(64)
                    proto_readable = True
                except OSError:
                    proto_readable = False

            record_check(
                ValidationCheck(
                    name=f"{part}_protocol_exists_and_readable",
                    passed=proto_ok and proto_readable,
                    severity="error",
                    message=(
                        f"[{part}] Protocol file exists and is readable: {proto_path}"
                        if (proto_ok and proto_readable)
                        else f"[{part}] Protocol file missing or unreadable: {proto_path}"
                    ),
                )
            )

            audio_ok = audio_dir.exists() and audio_dir.is_dir()
            record_check(
                ValidationCheck(
                    name=f"{part}_audio_dir_exists",
                    passed=audio_ok,
                    severity="error",
                    message=(
                        f"[{part}] Audio directory exists: {audio_dir}"
                        if audio_ok
                        else f"[{part}] Audio directory missing: {audio_dir}"
                    ),
                )
            )

        # Early return if files/dirs are completely missing for all partitions
        if errors:
            return DatasetValidationReport(
                dataset=dataset_id,
                track=self.track,
                dataset_root=str(self.dataset_root),
                is_valid=False,
                checks=checks,
                errors=errors,
                warnings=warnings,
            )

        report: AntiSpoofInspectionReport = inspector.inspect()

        for part, summary in report.partitions.items():
            # Protocol parsing & unknown labels
            parse_ok = (
                len(summary.malformed_protocol_rows) == 0
                and len(summary.unknown_label_rows) == 0
                and summary.valid_parsed_entries > 0
            )
            record_check(
                ValidationCheck(
                    name=f"{part}_protocol_parse_clean",
                    passed=parse_ok,
                    severity="error",
                    message=(
                        f"[{part}] Parsed {summary.valid_parsed_entries} entries cleanly."
                        if parse_ok
                        else (
                            f"[{part}] Protocol errors: malformed={len(summary.malformed_protocol_rows)}, "
                            f"unknown_labels={len(summary.unknown_label_rows)}, valid={summary.valid_parsed_entries}."
                        )
                    ),
                    details={
                        "valid": summary.valid_parsed_entries,
                        "malformed_count": len(summary.malformed_protocol_rows),
                        "unknown_label_count": len(summary.unknown_label_rows),
                    },
                )
            )

            # Duplicate IDs within partition
            dup_ok = len(summary.duplicate_protocol_ids) == 0
            record_check(
                ValidationCheck(
                    name=f"{part}_unique_protocol_ids",
                    passed=dup_ok,
                    severity="error",
                    message=(
                        f"[{part}] All protocol_ids are unique."
                        if dup_ok
                        else f"[{part}] Found {len(summary.duplicate_protocol_ids)} duplicate protocol_id entries."
                    ),
                )
            )

            # Referenced audio exists
            missing_ok = len(summary.missing_audio_files) == 0
            record_check(
                ValidationCheck(
                    name=f"{part}_audio_files_exist",
                    passed=missing_ok,
                    severity="error",
                    message=(
                        f"[{part}] All inspected audio files exist."
                        if missing_ok
                        else f"[{part}] Missing {len(summary.missing_audio_files)} referenced audio files."
                    ),
                    details={"missing_count": len(summary.missing_audio_files)},
                )
            )

            # Audio readability
            read_ok = len(summary.unreadable_audio_files) == 0
            record_check(
                ValidationCheck(
                    name=f"{part}_audio_readable",
                    passed=read_ok,
                    severity="error",
                    message=(
                        f"[{part}] All audio files decoded cleanly via SoundFile."
                        if read_ok
                        else f"[{part}] Found {len(summary.unreadable_audio_files)} unreadable or empty audio files."
                    ),
                    details={"unreadable_count": len(summary.unreadable_audio_files)},
                )
            )

            # Unreferenced audio files warning/error
            if self.max_samples is None:
                unref_ok = len(summary.unreferenced_audio_files) == 0
                record_check(
                    ValidationCheck(
                        name=f"{part}_no_unreferenced_audio",
                        passed=unref_ok,
                        severity="warning",
                        message=(
                            f"[{part}] No unreferenced orphan audio files found."
                            if unref_ok
                            else f"[{part}] Found {len(summary.unreferenced_audio_files)} unreferenced audio files in {summary.audio_dir}."
                        ),
                    )
                )

            # Unexpected formats
            fmt_ok = len(summary.unexpected_format_files) == 0
            record_check(
                ValidationCheck(
                    name=f"{part}_audio_format_supported",
                    passed=fmt_ok,
                    severity="error",
                    message=(
                        f"[{part}] All audio files use supported formats (.flac/.wav)."
                        if fmt_ok
                        else f"[{part}] Found {len(summary.unexpected_format_files)} files with unexpected format."
                    ),
                )
            )

        # Cross-partition protocol_id disjointness
        cross_id_ok = len(report.cross_partition_duplicate_protocol_ids) == 0
        record_check(
            ValidationCheck(
                name="cross_partition_protocol_id_disjoint",
                passed=cross_id_ok,
                severity="error",
                message=(
                    "Train, dev, and eval protocol identifiers do not overlap."
                    if cross_id_ok
                    else f"Cross-partition protocol_id overlap detected: {report.cross_partition_duplicate_protocol_ids}"
                ),
            )
        )

        # Speaker disjointness check (per ASVspoof 2019 protocol spec, train/dev/eval speakers are disjoint;
        # configurable because other future datasets such as ASVspoof 2021 may share dev/train speakers)
        spk_overlap_ok = len(report.speaker_overlap_across_partitions) == 0
        record_check(
            ValidationCheck(
                name="cross_partition_speaker_disjoint",
                passed=spk_overlap_ok,
                severity="error" if self.require_speaker_disjoint else "warning",
                message=(
                    "Speakers are strictly disjoint across evaluated partitions."
                    if spk_overlap_ok
                    else f"Speaker overlap detected across partitions: { {k: len(v) for k, v in report.speaker_overlap_across_partitions.items()} }"
                ),
                details=report.speaker_overlap_across_partitions,
            )
        )

        is_valid = len(errors) == 0
        return DatasetValidationReport(
            dataset=dataset_id,
            track=self.track,
            dataset_root=str(self.dataset_root),
            is_valid=is_valid,
            checks=checks,
            errors=errors,
            warnings=warnings,
            inspection_summary=report.to_summary_dict(),
        )
