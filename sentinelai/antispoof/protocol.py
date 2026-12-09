"""Official ASVspoof 2019 (LA & PA) protocol file parser.

Supports the official ASVspoof 2019 Countermeasure (CM) space-delimited protocol format:
    - LA: SPEAKER_ID AUDIO_FILE_NAME - SYSTEM_ID KEY
    - PA: SPEAKER_ID AUDIO_FILE_NAME ENVIRONMENT_ID ATTACK_ID KEY

Never infers labels or attack types from filenames and never silently discards
malformed lines, duplicate identifiers, or unknown labels.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from sentinelai.antispoof.exceptions import UnknownLabelError
from sentinelai.antispoof.labels import (
    AttackSubtype,
    RAW_KEY_TO_BINARY,
    map_protocol_label,
    normalize_track,
)


OFFICIAL_PROTOCOL_FILENAMES: Dict[str, Dict[str, str]] = {
    "LA": {
        "train": "ASVspoof2019.LA.cm.train.trn.txt",
        "dev": "ASVspoof2019.LA.cm.dev.trl.txt",
        "eval": "ASVspoof2019.LA.cm.eval.trl.txt",
    },
    "PA": {
        "train": "ASVspoof2019.PA.cm.train.trn.txt",
        "dev": "ASVspoof2019.PA.cm.dev.trl.txt",
        "eval": "ASVspoof2019.PA.cm.eval.trl.txt",
    },
}

OFFICIAL_AUDIO_DIRNAMES: Dict[str, Dict[str, str]] = {
    "LA": {
        "train": "ASVspoof2019_LA_train/flac",
        "dev": "ASVspoof2019_LA_dev/flac",
        "eval": "ASVspoof2019_LA_eval/flac",
    },
    "PA": {
        "train": "ASVspoof2019_PA_train/flac",
        "dev": "ASVspoof2019_PA_dev/flac",
        "eval": "ASVspoof2019_PA_eval/flac",
    },
}

OFFICIAL_PROTOCOL_DIRNAMES: Dict[str, str] = {
    "LA": "ASVspoof2019_LA_cm_protocols",
    "PA": "ASVspoof2019_PA_cm_protocols",
}


@dataclass(frozen=True)
class ProtocolRecord:
    """Single parsed row from an ASVspoof 2019 CM protocol file."""

    track: str
    partition: str
    line_number: int
    speaker_id: str
    protocol_id: str
    environment_id: str
    original_attack_id: str
    original_protocol_label: str
    binary_label: int
    attack_subtype: AttackSubtype
    is_known_attack_id: bool
    warning: Optional[str] = None


@dataclass(frozen=True)
class MalformedProtocolRow:
    """Diagnostic record for an unparseable or invalid protocol row."""

    partition: str
    line_number: int
    raw_line: str
    reason: str


@dataclass(frozen=True)
class DuplicateProtocolId:
    """Diagnostic record for a duplicate AUDIO_FILE_NAME / protocol_id."""

    partition: str
    protocol_id: str
    first_line_number: int
    duplicate_line_number: int


@dataclass
class ProtocolParseResult:
    """Complete structured output from parsing a protocol file."""

    protocol_path: Path
    track: str
    partition: str
    total_nonempty_lines: int = 0
    records: List[ProtocolRecord] = field(default_factory=list)
    malformed_rows: List[MalformedProtocolRow] = field(default_factory=list)
    unknown_label_rows: List[MalformedProtocolRow] = field(default_factory=list)
    duplicate_ids: List[DuplicateProtocolId] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        """Return True if malformed lines, unknown keys, or duplicate IDs were found."""
        return bool(self.malformed_rows or self.unknown_label_rows or self.duplicate_ids)


def parse_asvspoof2019_protocol(
    protocol_path: Path,
    track: str,
    partition: str,
    strict_attack_id: bool = False,
) -> ProtocolParseResult:
    """Parse an official ASVspoof 2019 LA or PA CM protocol text file.

    Args:
        protocol_path: Path to the protocol `.txt` file.
        track: Track identifier ('LA' or 'PA').
        partition: Partition name ('train', 'dev', or 'eval').
        strict_attack_id: If True, unrecognized spoof attack/system IDs are
            recorded as `unknown_label_rows` errors instead of `unknown_spoof`.

    Returns:
        ProtocolParseResult containing valid records and all encountered errors/warnings.

    Raises:
        FileNotFoundError: If `protocol_path` does not exist.
        OSError: If `protocol_path` cannot be opened/read.
    """
    norm_track = normalize_track(track)
    path = Path(protocol_path)
    if not path.exists():
        raise FileNotFoundError(f"Protocol file not found: {path}")

    result = ProtocolParseResult(
        protocol_path=path,
        track=norm_track,
        partition=partition,
    )

    seen_protocol_ids: Dict[str, int] = {}

    with open(path, "r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue

            result.total_nonempty_lines += 1
            tokens = stripped.split()

            if len(tokens) != 5:
                result.malformed_rows.append(
                    MalformedProtocolRow(
                        partition=partition,
                        line_number=line_number,
                        raw_line=stripped,
                        reason=(
                            f"Expected 5 space-delimited columns in ASVspoof 2019 {norm_track} "
                            f"CM protocol, found {len(tokens)}."
                        ),
                    )
                )
                continue

            speaker_id, protocol_id, env_id, attack_id, raw_key = tokens

            if not speaker_id or speaker_id == "-":
                result.malformed_rows.append(
                    MalformedProtocolRow(
                        partition=partition,
                        line_number=line_number,
                        raw_line=stripped,
                        reason="Missing or placeholder speaker_id in column 1.",
                    )
                )
                continue

            if not protocol_id or protocol_id == "-":
                result.malformed_rows.append(
                    MalformedProtocolRow(
                        partition=partition,
                        line_number=line_number,
                        raw_line=stripped,
                        reason="Missing or placeholder audio protocol_id in column 2.",
                    )
                )
                continue

            # Detect duplicate identifiers before or alongside label validation
            if protocol_id in seen_protocol_ids:
                result.duplicate_ids.append(
                    DuplicateProtocolId(
                        partition=partition,
                        protocol_id=protocol_id,
                        first_line_number=seen_protocol_ids[protocol_id],
                        duplicate_line_number=line_number,
                    )
                )
            else:
                seen_protocol_ids[protocol_id] = line_number

            # Validate ground-truth key in column 5 (and detect swapped-column formats)
            key_lower = raw_key.lower()
            if key_lower not in RAW_KEY_TO_BINARY:
                key_elsewhere = [
                    idx + 1
                    for idx, tok in enumerate(tokens[:-1])
                    if tok.lower() in RAW_KEY_TO_BINARY
                ]
                if key_elsewhere:
                    reason = (
                        f"Column order mismatch: ground-truth key expected in column 5, "
                        f"found in column {key_elsewhere[0]} ('{raw_key}' in col 5)."
                    )
                else:
                    reason = (
                        f"Unknown ground-truth key '{raw_key}' in column 5. "
                        "Expected 'bonafide' or 'spoof'."
                    )
                result.unknown_label_rows.append(
                    MalformedProtocolRow(
                        partition=partition,
                        line_number=line_number,
                        raw_line=stripped,
                        reason=reason,
                    )
                )
                continue

            try:
                mapping = map_protocol_label(
                    track=norm_track,
                    raw_key=raw_key,
                    raw_attack_id=attack_id,
                    strict_attack_id=strict_attack_id,
                )
            except UnknownLabelError as exc:
                result.unknown_label_rows.append(
                    MalformedProtocolRow(
                        partition=partition,
                        line_number=line_number,
                        raw_line=stripped,
                        reason=str(exc),
                    )
                )
                continue

            if mapping.warning:
                result.warnings.append(
                    f"[{partition} line {line_number} | {protocol_id}] {mapping.warning}"
                )

            result.records.append(
                ProtocolRecord(
                    track=norm_track,
                    partition=partition,
                    line_number=line_number,
                    speaker_id=speaker_id,
                    protocol_id=protocol_id,
                    environment_id=env_id,
                    original_attack_id=mapping.original_attack_id,
                    original_protocol_label=mapping.original_protocol_label,
                    binary_label=mapping.binary_label,
                    attack_subtype=mapping.attack_subtype,
                    is_known_attack_id=mapping.is_known_attack_id,
                    warning=mapping.warning,
                )
            )

    return result
