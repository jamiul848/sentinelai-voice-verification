"""Classification label definitions and protocol label mappings for anti-spoofing.

Conventions:
    - Binary labels: 0 = bonafide, 1 = spoof
    - Attack subtypes: bonafide, tts, voice_conversion, replay, unknown_spoof
"""

from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import Dict, Optional

from sentinelai.antispoof.exceptions import UnknownLabelError


class BinaryClass(IntEnum):
    """Binary ground-truth classification convention."""

    BONAFIDE = 0
    SPOOF = 1


class AttackSubtype(str, Enum):
    """Detailed spoofing attack taxonomy supported across tracks."""

    BONAFIDE = "bonafide"
    TTS = "tts"
    VOICE_CONVERSION = "voice_conversion"
    REPLAY = "replay"
    UNKNOWN_SPOOF = "unknown_spoof"


BINARY_LABEL_NAMES: Dict[int, str] = {
    int(BinaryClass.BONAFIDE): "bonafide",
    int(BinaryClass.SPOOF): "spoof",
}

RAW_KEY_TO_BINARY: Dict[str, BinaryClass] = {
    "bonafide": BinaryClass.BONAFIDE,
    "spoof": BinaryClass.SPOOF,
}

# Official ASVspoof 2019 Logical Access (LA) attack system mappings (A01-A19).
# Source: ASVspoof 2019 Evaluation Plan & Nautsch et al. / Wang et al.
# Note on A13-A15: Officially TTS-VC hybrid systems (synthetic acoustic features
# transformed via voice conversion waveform filtering/vocoders). Mapped to
# AttackSubtype.VOICE_CONVERSION while preserving the exact original system_id
# in `original_attack_id` (see docs/antispoof/LABEL_MAPPING.md).
ASVSPOOF2019_LA_SYSTEM_SUBTYPES: Dict[str, AttackSubtype] = {
    # Known attacks (Train & Dev)
    "A01": AttackSubtype.TTS,
    "A02": AttackSubtype.TTS,
    "A03": AttackSubtype.TTS,
    "A04": AttackSubtype.TTS,
    "A05": AttackSubtype.VOICE_CONVERSION,
    "A06": AttackSubtype.VOICE_CONVERSION,
    # Evaluation attacks
    "A07": AttackSubtype.TTS,
    "A08": AttackSubtype.TTS,
    "A09": AttackSubtype.TTS,
    "A10": AttackSubtype.TTS,
    "A11": AttackSubtype.TTS,
    "A12": AttackSubtype.TTS,
    "A13": AttackSubtype.VOICE_CONVERSION,  # Hybrid TTS-VC
    "A14": AttackSubtype.VOICE_CONVERSION,  # Hybrid TTS-VC
    "A15": AttackSubtype.VOICE_CONVERSION,  # Hybrid TTS-VC
    "A16": AttackSubtype.TTS,
    "A17": AttackSubtype.VOICE_CONVERSION,
    "A18": AttackSubtype.VOICE_CONVERSION,
    "A19": AttackSubtype.VOICE_CONVERSION,
}

# Official ASVspoof 2019 Physical Access (PA) replay attack identifiers.
# Replay attack config is encoded by 2 characters from {A, B, C} x {A, B, C}
# representing attacker-to-talker recording distance and loudspeaker quality.
ASVSPOOF2019_PA_ATTACK_IDS: Dict[str, AttackSubtype] = {
    f"{d}{q}": AttackSubtype.REPLAY
    for d in ("A", "B", "C")
    for q in ("A", "B", "C")
}


@dataclass(frozen=True)
class LabelMappingResult:
    """Result of mapping raw protocol metadata to internal anti-spoofing labels."""

    binary_label: int
    binary_name: str
    attack_subtype: AttackSubtype
    original_protocol_label: str
    original_attack_id: str
    is_known_attack_id: bool
    warning: Optional[str] = None


def normalize_track(track: str) -> str:
    """Normalize track name to 'LA' or 'PA'."""
    normalized = track.strip().upper()
    if normalized in {"LA", "ASVSPOOF2019_LA"}:
        return "LA"
    if normalized in {"PA", "ASVSPOOF2019_PA"}:
        return "PA"
    raise ValueError(f"Unsupported ASVspoof track '{track}'. Expected 'LA' or 'PA'.")


def map_protocol_label(
    track: str,
    raw_key: str,
    raw_attack_id: str = "-",
    strict_attack_id: bool = False,
) -> LabelMappingResult:
    """Map official protocol label metadata to internal binary label and attack subtype.

    Never infers labels from filenames; inspects only official protocol columns.

    Args:
        track: Dataset track ('LA' or 'PA').
        raw_key: Ground-truth key from protocol ('bonafide' or 'spoof').
        raw_attack_id: System/attack identifier from protocol column 4.
        strict_attack_id: If True, unrecognized attack IDs on spoof rows raise
            UnknownLabelError instead of mapping to AttackSubtype.UNKNOWN_SPOOF.

    Raises:
        UnknownLabelError: If `raw_key` is invalid, or if `raw_attack_id` is
            unknown under `strict_attack_id=True`.
    """
    norm_track = normalize_track(track)
    clean_key = raw_key.strip().lower()
    clean_attack_id = raw_attack_id.strip() if raw_attack_id else "-"

    if clean_key not in RAW_KEY_TO_BINARY:
        raise UnknownLabelError(
            f"Unknown protocol key '{raw_key}'. Expected one of {sorted(RAW_KEY_TO_BINARY.keys())}."
        )

    binary = RAW_KEY_TO_BINARY[clean_key]

    if binary == BinaryClass.BONAFIDE:
        warning: Optional[str] = None
        if clean_attack_id not in {"-", ""}:
            warning = (
                f"Bonafide row carried unexpected non-placeholder attack_id '{clean_attack_id}'."
            )
        return LabelMappingResult(
            binary_label=int(BinaryClass.BONAFIDE),
            binary_name="bonafide",
            attack_subtype=AttackSubtype.BONAFIDE,
            original_protocol_label=clean_key,
            original_attack_id=clean_attack_id,
            is_known_attack_id=True,
            warning=warning,
        )

    # binary == BinaryClass.SPOOF
    lookup_id = clean_attack_id.upper()
    if norm_track == "LA":
        subtype = ASVSPOOF2019_LA_SYSTEM_SUBTYPES.get(lookup_id)
        if subtype is not None:
            return LabelMappingResult(
                binary_label=int(BinaryClass.SPOOF),
                binary_name="spoof",
                attack_subtype=subtype,
                original_protocol_label=clean_key,
                original_attack_id=clean_attack_id,
                is_known_attack_id=True,
            )
        msg = (
            f"Unrecognized LA spoof system_id '{clean_attack_id}'. "
            "Not in official A01-A19 mapping."
        )
        if strict_attack_id:
            raise UnknownLabelError(msg)
        return LabelMappingResult(
            binary_label=int(BinaryClass.SPOOF),
            binary_name="spoof",
            attack_subtype=AttackSubtype.UNKNOWN_SPOOF,
            original_protocol_label=clean_key,
            original_attack_id=clean_attack_id,
            is_known_attack_id=False,
            warning=msg,
        )

    # norm_track == "PA"
    subtype = ASVSPOOF2019_PA_ATTACK_IDS.get(lookup_id)
    if subtype is not None:
        return LabelMappingResult(
            binary_label=int(BinaryClass.SPOOF),
            binary_name="spoof",
            attack_subtype=subtype,
            original_protocol_label=clean_key,
            original_attack_id=clean_attack_id,
            is_known_attack_id=True,
        )
    msg = (
        f"Unrecognized PA replay attack_id '{clean_attack_id}'. "
        "Expected one of AA..CC for ASVspoof 2019 PA."
    )
    if strict_attack_id:
        raise UnknownLabelError(msg)
    return LabelMappingResult(
        binary_label=int(BinaryClass.SPOOF),
        binary_name="spoof",
        attack_subtype=AttackSubtype.UNKNOWN_SPOOF,
        original_protocol_label=clean_key,
        original_attack_id=clean_attack_id,
        is_known_attack_id=False,
        warning=msg,
    )
