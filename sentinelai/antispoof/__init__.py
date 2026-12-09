"""Sentinel Voice Anti-Spoofing Research Module (Stage AS-1).

Provides dataset inspection, validation, official ASVspoof 2019 protocol parsing,
classification label mapping, and deterministic manifest generation, kept
strictly isolated from the existing ECAPA-TDNN speaker verification module.
"""

from sentinelai.antispoof.config import (
    AntiSpoofConfig,
    PartitionPathsConfig,
    ReproducibilityConfig,
    TrackDatasetConfig,
    load_antispoof_config,
)
from sentinelai.antispoof.exceptions import (
    AntiSpoofAudioError,
    AntiSpoofError,
    AntiSpoofInferenceError,
    AntiSpoofModelLoadError,
    AntiSpoofModelNotFoundError,
    AntiSpoofPayloadTooLargeError,
    AntiSpoofTimeoutError,
    DatasetValidationError,
    ProtocolParseError,
    UnknownLabelError,
)
from sentinelai.antispoof.features import (
    DEFAULT_NORMALIZATION_PATH,
    LCNNFeatureExtractor,
    LFCCExtractionResult,
    LFCCFeatureConfig,
    load_normalization_stats,
)
from sentinelai.antispoof.model_arch import (
    LCNN_EXPECTED_INPUT_SHAPE,
    LCNN_EXPECTED_PARAMETER_COUNT,
    LCNNSmall,
    MFM,
    count_trainable_parameters,
)
from sentinelai.antispoof.model_loader import (
    DEFAULT_CHECKPOINT_PATH,
    LCNNModelLoader,
    LoadedLCNNArtifacts,
    PRELIMINARY_MODEL_IDENTIFIER,
    get_lcnn_model_loader,
    reset_lcnn_model_loader,
)
from sentinelai.antispoof.schemas import AntiSpoofCheckResponse, AntiSpoofHealthResponse
from sentinelai.antispoof.service import AntiSpoofInferenceService
from sentinelai.antispoof.inspector import (
    ASVspoofInspector,
    AntiSpoofInspectionReport,
    InspectedAudioEntry,
    PartitionInspectionSummary,
)
from sentinelai.antispoof.labels import (
    ASVSPOOF2019_LA_SYSTEM_SUBTYPES,
    ASVSPOOF2019_PA_ATTACK_IDS,
    AttackSubtype,
    BINARY_LABEL_NAMES,
    BinaryClass,
    LabelMappingResult,
    map_protocol_label,
)
from sentinelai.antispoof.manifest import (
    MANIFEST_COLUMNS,
    ManifestGenerator,
    ManifestRow,
)
from sentinelai.antispoof.protocol import (
    DuplicateProtocolId,
    MalformedProtocolRow,
    OFFICIAL_AUDIO_DIRNAMES,
    OFFICIAL_PROTOCOL_DIRNAMES,
    OFFICIAL_PROTOCOL_FILENAMES,
    ProtocolParseResult,
    ProtocolRecord,
    parse_asvspoof2019_protocol,
)
from sentinelai.antispoof.validator import (
    ASVspoofValidator,
    DatasetValidationReport,
    VALID_ASVSPOOF_PARTITIONS,
    ValidationCheck,
)

__all__ = [
    "ASVSPOOF2019_LA_SYSTEM_SUBTYPES",
    "ASVSPOOF2019_PA_ATTACK_IDS",
    "ASVspoofInspector",
    "ASVspoofValidator",
    "AntiSpoofAudioError",
    "AntiSpoofCheckResponse",
    "AntiSpoofConfig",
    "AntiSpoofError",
    "AntiSpoofHealthResponse",
    "AntiSpoofInferenceError",
    "AntiSpoofInferenceService",
    "AntiSpoofInspectionReport",
    "AntiSpoofModelLoadError",
    "AntiSpoofModelNotFoundError",
    "AntiSpoofPayloadTooLargeError",
    "AntiSpoofTimeoutError",
    "AttackSubtype",
    "BINARY_LABEL_NAMES",
    "BinaryClass",
    "DEFAULT_CHECKPOINT_PATH",
    "DEFAULT_NORMALIZATION_PATH",
    "DatasetValidationError",
    "DatasetValidationReport",
    "DuplicateProtocolId",
    "InspectedAudioEntry",
    "LCNNFeatureExtractor",
    "LCNNModelLoader",
    "LCNNSmall",
    "LCNN_EXPECTED_INPUT_SHAPE",
    "LCNN_EXPECTED_PARAMETER_COUNT",
    "LFCCExtractionResult",
    "LFCCFeatureConfig",
    "LabelMappingResult",
    "LoadedLCNNArtifacts",
    "MANIFEST_COLUMNS",
    "MFM",
    "MalformedProtocolRow",
    "ManifestGenerator",
    "ManifestRow",
    "OFFICIAL_AUDIO_DIRNAMES",
    "OFFICIAL_PROTOCOL_DIRNAMES",
    "OFFICIAL_PROTOCOL_FILENAMES",
    "PRELIMINARY_MODEL_IDENTIFIER",
    "PartitionInspectionSummary",
    "PartitionPathsConfig",
    "ProtocolParseError",
    "ProtocolParseResult",
    "ProtocolRecord",
    "ReproducibilityConfig",
    "TrackDatasetConfig",
    "UnknownLabelError",
    "VALID_ASVSPOOF_PARTITIONS",
    "ValidationCheck",
    "count_trainable_parameters",
    "get_lcnn_model_loader",
    "load_antispoof_config",
    "load_normalization_stats",
    "map_protocol_label",
    "parse_asvspoof2019_protocol",
    "reset_lcnn_model_loader",
]
