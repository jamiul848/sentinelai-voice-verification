"""Lazy thread-safe loader for the preliminary LCNN anti-spoofing checkpoint."""

from dataclasses import dataclass
import logging
from pathlib import Path
from threading import Lock
from typing import Any, Dict, Literal, Optional

import numpy as np
import torch

from sentinelai.antispoof.exceptions import (
    AntiSpoofModelLoadError,
    AntiSpoofModelNotFoundError,
)
from sentinelai.antispoof.features import (
    DEFAULT_NORMALIZATION_PATH,
    load_normalization_stats,
)
from sentinelai.antispoof.model_arch import (
    LCNN_EXPECTED_PARAMETER_COUNT,
    LCNNSmall,
    count_trainable_parameters,
)

logger = logging.getLogger(__name__)

DEFAULT_CHECKPOINT_PATH = Path("models/antispoof/lcnn_small_best.pth")
PRELIMINARY_MODEL_IDENTIFIER = "lcnn-lfcc-asvspoof2019-la-preliminary"


@dataclass
class LoadedLCNNArtifacts:
    """Loaded LCNN PyTorch model and training-set LFCC normalization statistics."""

    model: LCNNSmall
    mean: np.ndarray
    std: np.ndarray
    device: torch.device
    checkpoint_path: Path
    normalization_path: Path
    epoch: Optional[int] = None
    dev_eer_metadata: Optional[float] = None
    dev_threshold_metadata: Optional[float] = None
    label_mapping: Dict[str, int] | None = None


def _load_trusted_checkpoint_dict(checkpoint_path: Path, device: torch.device) -> Dict[str, Any]:
    """Load trusted local PyTorch checkpoint accounting for NumPy scalar metadata."""
    try:
        # PyTorch 2.6+ defaults to weights_only=True; checkpoint contains NumPy scalar
        # metadata (dev_eer, dev_threshold), so allowlist scalar global first.
        safe_globals_ctx = getattr(torch.serialization, "safe_globals", None)
        scalar_global = getattr(getattr(np, "_core", None), "multiarray", None)
        scalar_cls = getattr(scalar_global, "scalar", None)

        if safe_globals_ctx is not None and scalar_cls is not None:
            try:
                with safe_globals_ctx([scalar_cls]):
                    loaded = torch.load(
                        str(checkpoint_path),
                        map_location=device,
                        weights_only=True,
                    )
            except Exception:
                # Trusted local checkpoint with auxiliary Python/NumPy metadata
                loaded = torch.load(
                    str(checkpoint_path),
                    map_location=device,
                    weights_only=False,
                )
        else:
            loaded = torch.load(
                str(checkpoint_path),
                map_location=device,
                weights_only=False,
            )
    except Exception as exc:
        raise AntiSpoofModelLoadError(
            f"Failed to deserialize LCNN checkpoint '{checkpoint_path}': {exc}"
        ) from exc

    if not isinstance(loaded, dict) or "model_state_dict" not in loaded:
        raise AntiSpoofModelLoadError(
            f"Invalid LCNN checkpoint format in '{checkpoint_path}': missing 'model_state_dict'."
        )
    return loaded


class LCNNModelLoader:
    """Thread-safe lazy loader for LCNNSmall checkpoint and normalization stats."""

    def __init__(
        self,
        checkpoint_path: Path = DEFAULT_CHECKPOINT_PATH,
        normalization_path: Path = DEFAULT_NORMALIZATION_PATH,
        device: Literal["auto", "cpu", "cuda"] = "auto",
    ) -> None:
        self.checkpoint_path = Path(checkpoint_path)
        self.normalization_path = Path(normalization_path)
        self.device_preference = device
        self._artifacts: Optional[LoadedLCNNArtifacts] = None
        self._lock = Lock()

    @property
    def is_loaded(self) -> bool:
        """Return True when the LCNN model and normalization stats are cached in RAM."""
        return self._artifacts is not None

    @property
    def checkpoint_exists(self) -> bool:
        """Return True if the checkpoint file exists on disk without loading weights."""
        return self.checkpoint_path.exists() and self.checkpoint_path.is_file()

    @property
    def normalization_exists(self) -> bool:
        """Return True if the normalization archive exists on disk."""
        return self.normalization_path.exists() and self.normalization_path.is_file()

    def get_device(self) -> torch.device:
        """Resolve configured compute device ('cuda' if available under 'auto', else 'cpu')."""
        if self.device_preference == "auto":
            return torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if self.device_preference == "cuda" and not torch.cuda.is_available():
            raise AntiSpoofModelLoadError(
                "CUDA explicitly requested for LCNN loader, but CUDA is unavailable."
            )
        return torch.device(self.device_preference)

    def load(self, force_reload: bool = False) -> LoadedLCNNArtifacts:
        """Load LCNN model weights (strict=True) and normalization stats lazily."""
        with self._lock:
            if self._artifacts is not None and not force_reload:
                return self._artifacts

            if not self.checkpoint_exists:
                raise AntiSpoofModelNotFoundError(
                    f"LCNN anti-spoofing checkpoint not found at '{self.checkpoint_path}'."
                )

            mean, std = load_normalization_stats(self.normalization_path)
            device = self.get_device()
            ckpt = _load_trusted_checkpoint_dict(self.checkpoint_path, device=device)

            model = LCNNSmall(num_classes=2)
            param_count = count_trainable_parameters(model)
            if param_count != LCNN_EXPECTED_PARAMETER_COUNT:
                raise AntiSpoofModelLoadError(
                    f"LCNN parameter count mismatch: expected {LCNN_EXPECTED_PARAMETER_COUNT}, "
                    f"got {param_count}."
                )

            try:
                model.load_state_dict(ckpt["model_state_dict"], strict=True)
            except Exception as exc:
                raise AntiSpoofModelLoadError(
                    f"Failed strict=True state_dict load from '{self.checkpoint_path}': {exc}"
                ) from exc

            model.to(device)
            model.eval()

            raw_epoch = ckpt.get("epoch")
            raw_eer = ckpt.get("dev_eer")
            raw_thresh = ckpt.get("dev_threshold")
            raw_label_map = ckpt.get("label_mapping")

            artifacts = LoadedLCNNArtifacts(
                model=model,
                mean=mean,
                std=std,
                device=device,
                checkpoint_path=self.checkpoint_path,
                normalization_path=self.normalization_path,
                epoch=int(raw_epoch) if raw_epoch is not None else None,
                dev_eer_metadata=float(raw_eer) if raw_eer is not None else None,
                dev_threshold_metadata=float(raw_thresh) if raw_thresh is not None else None,
                label_mapping=dict(raw_label_map) if isinstance(raw_label_map, dict) else None,
            )
            self._artifacts = artifacts
            logger.info(
                "Loaded preliminary LCNN anti-spoofing checkpoint '%s' on %s (%d params).",
                self.checkpoint_path,
                device,
                param_count,
            )
            return artifacts

    def unload(self) -> None:
        """Unload cached LCNN model artifacts from memory."""
        with self._lock:
            if self._artifacts is not None:
                self._artifacts = None
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                logger.info("LCNN anti-spoofing model unloaded from memory.")


_default_lcnn_loader: Optional[LCNNModelLoader] = None


def get_lcnn_model_loader() -> LCNNModelLoader:
    """Return shared singleton LCNNModelLoader instance."""
    global _default_lcnn_loader
    if _default_lcnn_loader is None:
        _default_lcnn_loader = LCNNModelLoader()
    return _default_lcnn_loader


def reset_lcnn_model_loader() -> None:
    """Reset the singleton LCNN loader (primarily for isolated test fixtures)."""
    global _default_lcnn_loader
    if _default_lcnn_loader is not None:
        _default_lcnn_loader.unload()
    _default_lcnn_loader = None
