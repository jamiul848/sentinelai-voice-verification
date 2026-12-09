# Sentinel Voice Anti-Spoofing Module (`sentinelai.antispoof`)

## Purpose

This package implements the standalone **Speech Anti-Spoofing / Countermeasure (CM)** subsystem for Sentinel Voice. It is strictly isolated from the existing ECAPA-TDNN speaker verification engine, voice enrollment, authentication logic, PostgreSQL schemas, and frontend flows.

It spans:
1. **Stage AS-1 (Research & Dataset Preparation):** Official ASVspoof 2019 (LA & PA) protocol parsing, label mapping, dataset inspection/validation, and portable deterministic manifest generation.
2. **Phase 1 / 1.1 (Independent LCNN Inference Backend):** Preliminary PyTorch LFCC + LCNN inference service and FastAPI endpoints hardened with error sanitization, LFCC transform caching, bounded chunked upload reading, and thread-safe timeout control.

---

## Package Structure

### Dataset & Research Utilities (Stage AS-1)
- `config.py` — Pydantic configuration models and YAML loader (`configs/antispoof/asvspoof2019.yaml`).
- `labels.py` — Canonical binary label convention (`0 = bonafide`, `1 = spoof`) and attack subtype mapping (`bonafide`, `tts`, `voice_conversion`, `replay`, `unknown_spoof`).
- `protocol.py` — Strict parser for official ASVspoof 2019 LA & PA CM protocol `.txt` files.
- `inspector.py` — Header-only dataset inspector checking audio readability, sample rate, channels, duration, and protocol integrity.
- `validator.py` — Structural and protocol-compliance validator for `train`/`dev`/`eval` partitions.
- `manifest.py` — Deterministic portable CSV/JSON manifest builder using relative dataset paths.

### Preliminary LCNN Inference Backend (Phase 1 / 1.1)
- `exceptions.py` — Typed errors (`AntiSpoofError`, `AntiSpoofModelNotFoundError`, `AntiSpoofModelLoadError`, `AntiSpoofAudioError`, `AntiSpoofPayloadTooLargeError`, `AntiSpoofInferenceError`, `AntiSpoofTimeoutError`).
- `model_arch.py` — Exact PyTorch `LCNNSmall` architecture (`122,882` trainable parameters) reproducing cells 9–11 of `SentinelAI_ECAPA_Training.ipynb`.
- `features.py` — Independent `LCNNFeatureExtractor` reproducing Colab LFCC extraction and `(mean, std)` normalization without ECAPA peak scaling.
- `model_loader.py` — Thread-safe lazy singleton loader (`LCNNModelLoader`) with `strict=True` weight loading and `.eval()` inference mode.
- `schemas.py` — Pydantic response schemas (`AntiSpoofCheckResponse`, `AntiSpoofHealthResponse`).
- `service.py` — `AntiSpoofInferenceService` with cached LFCC extractor, chunk-bounded upload reading, isolated concurrency semaphore, and thread-safe inference timeout protection.
- `api.py` — FastAPI router mounted at `/api/v1/antispoof` in `sentinelai/main.py`.

---

## Model Architecture & Preprocessing Specification

### 1. LCNN Architecture (`LCNNSmall`, 122,882 Parameters)
- **Feature Extractor:**
  - `Conv2d(1, 64, kernel_size=5, padding=2)` → `MFM` (64 → 32) → `MaxPool2d(2, 2)`
  - `Conv2d(32, 96, kernel_size=3, padding=1)` → `MFM` (96 → 48) → `MaxPool2d(2, 2)`
  - `Conv2d(48, 128, kernel_size=3, padding=1)` → `MFM` (128 → 64) → `MaxPool2d(2, 2)`
  - `Conv2d(64, 64, kernel_size=3, padding=1)` → `MFM` (64 → 32) → `AdaptiveAvgPool2d((1, 1))`
- **Classifier:**
  - `Flatten` → `Linear(32, 32)` → `ReLU` → `Dropout(0.3)` → `Linear(32, 2)`
- **Class Mapping:**
  - Index `0` = `bonafide` (genuine human speech)
  - Index `1` = `spoof` (synthesized or converted speech)

### 2. LFCC Feature Preprocessing (`[1, 1, 60, 800]`)
1. Validate WAV (`RIFF/WAVE`) or FLAC (`fLaC`) container headers.
2. Decode via `soundfile` as `float32`; average channels if multi-channel; resample to `16,000` Hz when required (**no** waveform peak normalization).
3. Extract LFCC features with `torchaudio.transforms.LFCC`:
   - `sample_rate=16000`, `n_filter=128`, `n_lfcc=60`
   - `speckwargs={"n_fft": 512, "win_length": 400, "hop_length": 160, "center": True}`
4. Convert to `float32` array `(frames, 60)` and normalize with training statistics: `(features - mean) / std`.
5. Align to `800` frames: center-crop recordings `> 800` frames; zero-pad recordings `< 800` frames **after** normalization.
6. Transpose and add batch/channel dimensions to shape `(1, 1, 60, 800)`.

### 3. Artifact Locations (Local / Gitignored)
- **Checkpoint:** `models/antispoof/lcnn_small_best.pth` (`model_state_dict`, `epoch`, `dev_eer`, `dev_threshold`, `normalization`, `label_mapping`)
- **Normalization Stats:** `models/antispoof/lcnn_normalization.npz` (`mean` shape `(60,)`, `std` shape `(60,)`)

---

## FastAPI Endpoints & Security Controls

### `POST /api/v1/antispoof/check`
- **Authentication:** Requires `Authorization: Bearer <access_token>` (`require_authenticated_user`).
- **Rate Limiting:** Protected by `RateLimiter("verification", key_type="user")`.
- **Input:** `multipart/form-data` field `file` (`.wav` or `.flac`, up to `10 MB` read via bounded chunks).
- **Outputs:** `prediction` (`"bonafide"` or `"spoof"`), `predicted_class` (`0` or `1`), `bonafide_score`, `spoof_score`, `processing_time_ms`, `audio_duration_sec`, `input_shape`, `model_identifier` (`"lcnn-lfcc-asvspoof2019-la-preliminary"`), and scope limitation flags.
- **Status Codes:**
  - `200 OK`: Successful classification.
  - `400 Bad Request`: Empty, truncated, corrupted, too short/long, or non-WAV/FLAC audio.
  - `401 Unauthorized`: Missing or invalid bearer token.
  - `413 Payload Too Large`: Upload exceeds configured maximum size.
  - `500 Internal Server Error`: Sanitized inference failure response (detailed error logged server-side).
  - `503 Service Unavailable`: Sanitized unavailable response when model checkpoint or normalization stats are missing/invalid.
  - `504 Gateway Timeout`: Inference exceeded configured timeout while preserving accurate concurrency semaphore bounds.

### `GET /api/v1/antispoof/health`
- Returns non-loading readiness metadata (`checkpoint_exists`, `normalization_exists`, `is_loaded`, `device`, `trained_scope`, `replay_detection_supported`) without triggering model weight loading or exposing filesystem paths.

---

## Research Limitations & Scope Notice

> **Important Preliminary Model Constraints:**
> - **`lcnn-lfcc-asvspoof2019-la-preliminary`** is a **preliminary model** trained on a **balanced subset** of ASVspoof 2019 Logical Access (`4,000` training / `1,000` development samples, `3` epochs).
> - Full ASVspoof 2019 development and evaluation benchmarking has **not** been completed on this checkpoint.
> - The subset development EER threshold saved inside the checkpoint metadata (`0.70053756`) is **not** used as an authoritative production security threshold.
> - **Physical replay detection is unsupported** (`replay_detection_supported: false`); this checkpoint covers Logical Access (TTS/VC) research testing only.
> - Anti-spoofing decisions are currently independent and are **not** combined with ECAPA-TDNN speaker verification gating.

---

## Stage AS-1 CLI Usage

```powershell
# Inspect ASVspoof 2019 LA (small-sample mode)
python scripts/antispoof/inspect_asvspoof.py --track LA --dataset-dir datasets/antispoof/ASVspoof2019/LA --max-samples 50

# Validate ASVspoof 2019 PA
python scripts/antispoof/validate_dataset.py --track PA --dataset-dir datasets/antispoof/ASVspoof2019/PA

# Generate deterministic CSV + JSON manifests
python scripts/antispoof/generate_dataset_manifest.py --track LA --dataset-dir datasets/antispoof/ASVspoof2019/LA --output-csv outputs/antispoof/asvspoof2019_la_manifest.csv --output-json outputs/antispoof/asvspoof2019_la_manifest.json
```

See [docs/antispoof/](../../docs/antispoof/) for detailed dataset guides, protocol specifications, label mappings, and training plans.
