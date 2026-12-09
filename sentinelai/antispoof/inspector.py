"""Dataset inspector for ASVspoof 2019 (LA and PA) anti-spoofing partitions.

Inspects protocol files, resolves audio paths relative to dataset root, checks
audio readability/format/sample-rate/channels/duration via SoundFile without
modifying source audio files or loading waveforms into memory, detects missing
and unreferenced audio files, malformed/duplicate protocol entries, and emits a
structured machine-readable report.
"""

from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import soundfile as sf

from sentinelai.antispoof.labels import normalize_track
from sentinelai.antispoof.protocol import (
    OFFICIAL_AUDIO_DIRNAMES,
    OFFICIAL_PROTOCOL_DIRNAMES,
    OFFICIAL_PROTOCOL_FILENAMES,
    ProtocolParseResult,
    ProtocolRecord,
    parse_asvspoof2019_protocol,
)


SUPPORTED_AUDIO_EXTENSIONS = (".flac", ".wav")


@dataclass
class InspectedAudioEntry:
    """Validated metadata combining a protocol record with its audio file header."""

    track: str
    partition: str
    protocol_id: str
    speaker_id: str
    relative_audio_path: str
    original_protocol_label: str
    original_attack_id: str
    environment_id: str
    binary_label: int
    attack_subtype: str
    sample_rate: Optional[int]
    channels: Optional[int]
    duration_seconds: Optional[float]
    audio_format: Optional[str]
    file_extension: str
    validation_status: str
    error_message: Optional[str] = None


@dataclass
class PartitionInspectionSummary:
    """Structured inspection summary for a single ASVspoof 2019 partition."""

    partition: str
    protocol_path: str
    audio_dir: str
    protocol_exists: bool = False
    audio_dir_exists: bool = False
    total_protocol_entries: int = 0
    valid_parsed_entries: int = 0
    bonafide_count: int = 0
    spoof_count: int = 0
    binary_counts: Dict[str, int] = field(default_factory=dict)
    attack_subtype_counts: Dict[str, int] = field(default_factory=dict)
    original_attack_id_counts: Dict[str, int] = field(default_factory=dict)
    unique_speakers: int = 0
    speaker_ids: List[str] = field(default_factory=list)
    sample_rate_distribution: Dict[str, int] = field(default_factory=dict)
    channel_distribution: Dict[str, int] = field(default_factory=dict)
    format_distribution: Dict[str, int] = field(default_factory=dict)
    unexpected_format_files: List[Dict[str, str]] = field(default_factory=list)
    total_duration_seconds: float = 0.0
    missing_audio_files: List[Dict[str, Any]] = field(default_factory=list)
    unreadable_audio_files: List[Dict[str, Any]] = field(default_factory=list)
    unreferenced_audio_files: List[str] = field(default_factory=list)
    malformed_protocol_rows: List[Dict[str, Any]] = field(default_factory=list)
    unknown_label_rows: List[Dict[str, Any]] = field(default_factory=list)
    duplicate_protocol_ids: List[Dict[str, Any]] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    sampled_limit: Optional[int] = None

    @property
    def has_errors(self) -> bool:
        """Return True if any integrity, parsing, or audio discrepancy exists."""
        return bool(
            not self.protocol_exists
            or not self.audio_dir_exists
            or self.missing_audio_files
            or self.unreadable_audio_files
            or self.malformed_protocol_rows
            or self.unknown_label_rows
            or self.duplicate_protocol_ids
            or self.unexpected_format_files
            or (self.sampled_limit is None and self.unreferenced_audio_files)
        )


@dataclass
class AntiSpoofInspectionReport:
    """Top-level machine-readable inspection report for ASVspoof 2019 track."""

    dataset: str
    track: str
    dataset_root: str
    generated_at_utc: str
    expected_sample_rate: int
    expected_channels: int
    max_samples_per_partition: Optional[int]
    partitions: Dict[str, PartitionInspectionSummary] = field(default_factory=dict)
    cross_partition_duplicate_protocol_ids: List[Dict[str, Any]] = field(default_factory=list)
    speaker_overlap_across_partitions: Dict[str, List[str]] = field(default_factory=dict)
    inspected_entries: List[InspectedAudioEntry] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        """Return True if any partition failed or cross-partition IDs overlap."""
        return bool(
            self.cross_partition_duplicate_protocol_ids
            or any(p.has_errors for p in self.partitions.values())
        )

    def to_summary_dict(self) -> Dict[str, Any]:
        """Return machine-readable JSON-serializable summary (excludes row-level entries)."""
        partitions_dict: Dict[str, Any] = {}
        for part_name, part_summary in self.partitions.items():
            d = asdict(part_summary)
            # Keep speaker_ids count concise in summary, or retain speaker list if small
            d["has_errors"] = part_summary.has_errors
            partitions_dict[part_name] = d

        return {
            "dataset": self.dataset,
            "track": self.track,
            "dataset_root": self.dataset_root,
            "generated_at_utc": self.generated_at_utc,
            "expected_sample_rate": self.expected_sample_rate,
            "expected_channels": self.expected_channels,
            "max_samples_per_partition": self.max_samples_per_partition,
            "overall_status": "FAIL" if self.has_errors else "PASS",
            "has_errors": self.has_errors,
            "cross_partition_duplicate_protocol_ids": self.cross_partition_duplicate_protocol_ids,
            "speaker_overlap_across_partitions": self.speaker_overlap_across_partitions,
            "partitions": partitions_dict,
        }

    def save_json(self, output_path: Path) -> Path:
        """Write machine-readable inspection summary to JSON."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(self.to_summary_dict(), handle, indent=2)
        return out


class ASVspoofInspector:
    """Inspector for ASVspoof 2019 Logical Access (LA) and Physical Access (PA)."""

    DEFAULT_PARTITIONS = ("train", "dev", "eval")

    def __init__(
        self,
        dataset_root: Path,
        track: str,
        partitions: Optional[List[str]] = None,
        expected_sample_rate: int = 16000,
        expected_channels: int = 1,
        expected_audio_extension: str = ".flac",
        strict_attack_id: bool = False,
        max_samples: Optional[int] = None,
    ) -> None:
        self.dataset_root = Path(dataset_root)
        self.track = normalize_track(track)
        self.partitions = list(partitions) if partitions else list(self.DEFAULT_PARTITIONS)
        self.expected_sample_rate = expected_sample_rate
        self.expected_channels = expected_channels
        self.expected_audio_extension = (
            expected_audio_extension.lower()
            if expected_audio_extension.startswith(".")
            else f".{expected_audio_extension.lower()}"
        )
        self.strict_attack_id = strict_attack_id
        self.max_samples = max_samples

    def resolve_track_root(self) -> Path:
        """Resolve whether user provided ASVspoof2019 root or direct LA/PA track root."""
        direct_proto = self.dataset_root / OFFICIAL_PROTOCOL_DIRNAMES[self.track]
        if direct_proto.exists():
            return self.dataset_root

        nested_track = self.dataset_root / self.track
        if (nested_track / OFFICIAL_PROTOCOL_DIRNAMES[self.track]).exists():
            return nested_track
        if nested_track.exists() and nested_track.is_dir():
            return nested_track

        return self.dataset_root

    def resolve_protocol_path(self, track_root: Path, partition: str) -> Path:
        """Resolve official protocol file path for a partition."""
        proto_dir = track_root / OFFICIAL_PROTOCOL_DIRNAMES[self.track]
        filename = OFFICIAL_PROTOCOL_FILENAMES[self.track].get(partition)
        if filename is None:
            raise ValueError(
                f"Unsupported partition '{partition}'. Expected one of {self.DEFAULT_PARTITIONS}."
            )
        return proto_dir / filename

    def resolve_audio_dir(self, track_root: Path, partition: str) -> Path:
        """Resolve official audio directory for a partition."""
        rel_dir = OFFICIAL_AUDIO_DIRNAMES[self.track].get(partition)
        if rel_dir is None:
            raise ValueError(
                f"Unsupported partition '{partition}'. Expected one of {self.DEFAULT_PARTITIONS}."
            )
        return track_root / rel_dir

    @staticmethod
    def _find_audio_file(audio_dir: Path, protocol_id: str) -> Optional[Path]:
        """Find audio file matching protocol_id inside audio_dir (.flac or .wav or any extension)."""
        # Prefer expected official extension first
        for ext in SUPPORTED_AUDIO_EXTENSIONS:
            candidate = audio_dir / f"{protocol_id}{ext}"
            if candidate.exists() and candidate.is_file():
                return candidate

        # Also detect unexpected formats with matching stem
        if audio_dir.exists():
            for match in sorted(audio_dir.glob(f"{protocol_id}.*")):
                if match.is_file():
                    return match
        return None

    def _inspect_audio_header(self, audio_path: Path) -> Tuple[Optional[int], Optional[int], Optional[float], Optional[str], Optional[str]]:
        """Read audio file metadata via SoundFile without loading audio into RAM."""
        try:
            size_bytes = audio_path.stat().st_size
            if size_bytes == 0:
                return None, None, None, None, "Empty audio file (0 bytes)."

            info = sf.info(str(audio_path))
            if info.samplerate <= 0 or info.frames <= 0:
                return (
                    info.samplerate,
                    info.channels,
                    0.0,
                    info.format,
                    "Audio header reports 0 frames or invalid sample rate.",
                )
            duration = float(info.frames) / float(info.samplerate)
            return int(info.samplerate), int(info.channels), round(duration, 6), str(info.format), None
        except Exception as exc:
            return None, None, None, None, f"Unreadable audio file: {exc}"

    def inspect(self) -> AntiSpoofInspectionReport:
        """Run full or sampled inspection across configured partitions."""
        track_root = self.resolve_track_root()
        dataset_id = f"asvspoof2019_{self.track.lower()}"

        report = AntiSpoofInspectionReport(
            dataset=dataset_id,
            track=self.track,
            dataset_root=str(self.dataset_root),
            generated_at_utc=datetime.now(timezone.utc).isoformat(),
            expected_sample_rate=self.expected_sample_rate,
            expected_channels=self.expected_channels,
            max_samples_per_partition=self.max_samples,
        )

        protocol_ids_by_partition: Dict[str, Set[str]] = {}
        speakers_by_partition: Dict[str, Set[str]] = {}

        for partition in self.partitions:
            proto_path = self.resolve_protocol_path(track_root, partition)
            audio_dir = self.resolve_audio_dir(track_root, partition)

            part_summary = PartitionInspectionSummary(
                partition=partition,
                protocol_path=str(proto_path),
                audio_dir=str(audio_dir),
                protocol_exists=proto_path.exists() and proto_path.is_file(),
                audio_dir_exists=audio_dir.exists() and audio_dir.is_dir(),
                sampled_limit=self.max_samples,
            )

            if not part_summary.protocol_exists:
                part_summary.warnings.append(f"Protocol file missing: {proto_path}")
                report.partitions[partition] = part_summary
                continue

            parse_res: ProtocolParseResult = parse_asvspoof2019_protocol(
                protocol_path=proto_path,
                track=self.track,
                partition=partition,
                strict_attack_id=self.strict_attack_id,
            )

            part_summary.total_protocol_entries = parse_res.total_nonempty_lines
            part_summary.valid_parsed_entries = len(parse_res.records)
            part_summary.malformed_protocol_rows = [asdict(r) for r in parse_res.malformed_rows]
            part_summary.unknown_label_rows = [asdict(r) for r in parse_res.unknown_label_rows]
            part_summary.duplicate_protocol_ids = [asdict(d) for d in parse_res.duplicate_ids]
            part_summary.warnings.extend(parse_res.warnings)

            # Track all valid protocol IDs & speakers before sampling truncation
            all_part_ids: Set[str] = {r.protocol_id for r in parse_res.records}
            protocol_ids_by_partition[partition] = all_part_ids
            part_speakers: Set[str] = {r.speaker_id for r in parse_res.records}
            speakers_by_partition[partition] = part_speakers
            part_summary.unique_speakers = len(part_speakers)
            part_summary.speaker_ids = sorted(part_speakers)

            # Check unreferenced audio files when audio_dir exists (full inspection mode)
            if part_summary.audio_dir_exists:
                disk_files = [p for p in sorted(audio_dir.iterdir()) if p.is_file()]
                for disk_file in disk_files:
                    if disk_file.stem not in all_part_ids:
                        part_summary.unreferenced_audio_files.append(disk_file.name)

            records_to_check: List[ProtocolRecord] = parse_res.records
            if self.max_samples is not None and self.max_samples >= 0:
                records_to_check = parse_res.records[: self.max_samples]

            subtype_counter: Counter[str] = Counter()
            attack_id_counter: Counter[str] = Counter()
            sr_counter: Counter[str] = Counter()
            ch_counter: Counter[str] = Counter()
            fmt_counter: Counter[str] = Counter()
            bonafide_count = 0
            spoof_count = 0

            for rec in records_to_check:
                if rec.binary_label == 0:
                    bonafide_count += 1
                else:
                    spoof_count += 1
                subtype_counter[rec.attack_subtype.value] += 1
                attack_id_counter[rec.original_attack_id] += 1

                audio_file = self._find_audio_file(audio_dir, rec.protocol_id)
                if audio_file is None:
                    expected_rel = (
                        Path(OFFICIAL_AUDIO_DIRNAMES[self.track][partition])
                        / f"{rec.protocol_id}{self.expected_audio_extension}"
                    ).as_posix()
                    part_summary.missing_audio_files.append(
                        {
                            "protocol_id": rec.protocol_id,
                            "line_number": rec.line_number,
                            "expected_relative_path": expected_rel,
                        }
                    )
                    report.inspected_entries.append(
                        InspectedAudioEntry(
                            track=self.track,
                            partition=partition,
                            protocol_id=rec.protocol_id,
                            speaker_id=rec.speaker_id,
                            relative_audio_path=expected_rel,
                            original_protocol_label=rec.original_protocol_label,
                            original_attack_id=rec.original_attack_id,
                            environment_id=rec.environment_id,
                            binary_label=rec.binary_label,
                            attack_subtype=rec.attack_subtype.value,
                            sample_rate=None,
                            channels=None,
                            duration_seconds=None,
                            audio_format=None,
                            file_extension="",
                            validation_status="missing_audio",
                            error_message="Audio file referenced in protocol does not exist.",
                        )
                    )
                    continue

                try:
                    rel_path = audio_file.relative_to(track_root).as_posix()
                except ValueError:
                    rel_path = audio_file.name

                ext = audio_file.suffix.lower()
                if ext not in SUPPORTED_AUDIO_EXTENSIONS:
                    part_summary.unexpected_format_files.append(
                        {
                            "protocol_id": rec.protocol_id,
                            "relative_path": rel_path,
                            "extension": ext,
                        }
                    )

                sr, ch, dur, fmt, read_err = self._inspect_audio_header(audio_file)
                if read_err is not None:
                    part_summary.unreadable_audio_files.append(
                        {
                            "protocol_id": rec.protocol_id,
                            "relative_path": rel_path,
                            "error": read_err,
                        }
                    )
                    status = "unreadable_audio"
                else:
                    assert sr is not None and ch is not None and dur is not None and fmt is not None
                    sr_counter[str(sr)] += 1
                    ch_counter[str(ch)] += 1
                    fmt_counter[fmt] += 1
                    part_summary.total_duration_seconds = round(
                        part_summary.total_duration_seconds + dur, 6
                    )

                    warnings_for_file: List[str] = []
                    if sr != self.expected_sample_rate:
                        warnings_for_file.append(
                            f"sample_rate={sr}!=expected_{self.expected_sample_rate}"
                        )
                    if ch != self.expected_channels:
                        warnings_for_file.append(
                            f"channels={ch}!=expected_{self.expected_channels}"
                        )
                    if ext not in SUPPORTED_AUDIO_EXTENSIONS:
                        warnings_for_file.append(f"unexpected_ext={ext}")

                    status = "warning:" + ";".join(warnings_for_file) if warnings_for_file else "valid"

                report.inspected_entries.append(
                    InspectedAudioEntry(
                        track=self.track,
                        partition=partition,
                        protocol_id=rec.protocol_id,
                        speaker_id=rec.speaker_id,
                        relative_audio_path=rel_path,
                        original_protocol_label=rec.original_protocol_label,
                        original_attack_id=rec.original_attack_id,
                        environment_id=rec.environment_id,
                        binary_label=rec.binary_label,
                        attack_subtype=rec.attack_subtype.value,
                        sample_rate=sr,
                        channels=ch,
                        duration_seconds=dur,
                        audio_format=fmt,
                        file_extension=ext,
                        validation_status=status,
                        error_message=read_err,
                    )
                )

            part_summary.bonafide_count = bonafide_count
            part_summary.spoof_count = spoof_count
            part_summary.binary_counts = {"bonafide": bonafide_count, "spoof": spoof_count}
            part_summary.attack_subtype_counts = dict(sorted(subtype_counter.items()))
            part_summary.original_attack_id_counts = dict(sorted(attack_id_counter.items()))
            part_summary.sample_rate_distribution = dict(sorted(sr_counter.items()))
            part_summary.channel_distribution = dict(sorted(ch_counter.items()))
            part_summary.format_distribution = dict(sorted(fmt_counter.items()))
            report.partitions[partition] = part_summary

        # Cross-partition protocol_id overlap check
        part_names = list(protocol_ids_by_partition.keys())
        for i in range(len(part_names)):
            for j in range(i + 1, len(part_names)):
                p1, p2 = part_names[i], part_names[j]
                id_overlap = sorted(protocol_ids_by_partition[p1] & protocol_ids_by_partition[p2])
                if id_overlap:
                    report.cross_partition_duplicate_protocol_ids.append(
                        {
                            "partitions": [p1, p2],
                            "count": len(id_overlap),
                            "sample_ids": id_overlap[:10],
                        }
                    )
                spk_overlap = sorted(speakers_by_partition[p1] & speakers_by_partition[p2])
                if spk_overlap:
                    report.speaker_overlap_across_partitions[f"{p1}_vs_{p2}"] = spk_overlap

        return report
