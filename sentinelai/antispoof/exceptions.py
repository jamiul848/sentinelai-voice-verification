"""Custom exceptions for the Sentinel Voice Anti-Spoofing (AS) module."""


class AntiSpoofError(Exception):
    """Base exception for all anti-spoofing module errors."""


class ProtocolParseError(AntiSpoofError):
    """Raised when an official anti-spoofing protocol file cannot be parsed."""


class UnknownLabelError(AntiSpoofError):
    """Raised when an unknown class key or attack identifier is encountered."""


class DatasetValidationError(AntiSpoofError):
    """Raised when dataset validation fails structural or integrity checks."""


class AntiSpoofModelNotFoundError(AntiSpoofError):
    """Raised when the trained LCNN checkpoint or normalization file is missing."""


class AntiSpoofModelLoadError(AntiSpoofError):
    """Raised when loading the LCNN model or normalization statistics fails."""


class AntiSpoofAudioError(AntiSpoofError):
    """Raised when uploaded audio for anti-spoofing fails validation or decoding."""


class AntiSpoofPayloadTooLargeError(AntiSpoofAudioError):
    """Raised when an uploaded audio payload exceeds the maximum allowed byte size."""


class AntiSpoofInferenceError(AntiSpoofError):
    """Raised when LCNN forward-pass inference fails or produces non-finite outputs."""


class AntiSpoofTimeoutError(AntiSpoofError):
    """Raised when LCNN anti-spoofing inference exceeds the configured timeout."""
