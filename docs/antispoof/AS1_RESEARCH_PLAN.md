# Stage AS-1 Research Plan: Speech Anti-Spoofing Foundation

**Project:** Sentinel Voice — Standalone Anti-Spoofing Countermeasure (CM) Module  
**Stage:** AS-1 (Research and Dataset Preparation)  
**Status:** Active Foundation Stage (No Model Training / No Production Integration)  
**Documentation Checked:** December 6, 2026 (`https://www.asvspoof.org/`)  

---

## 1. What Anti-Spoofing Means

Speech anti-spoofing — also referred to as **presentation attack detection (PAD)** or **spoofing countermeasures (CM)** — is the task of determining whether a presented speech recording originates from a **live, genuine human speaker (`bonafide`)** or from a **synthesized, manipulated, or replayed attack (`spoof`)**.

---

## 2. Why Speaker Verification Alone Cannot Detect Replay or Synthetic Speech

Existing speaker verification (SV) systems — including Sentinel Voice's **SpeechBrain ECAPA-TDNN** embedding extractor — are trained with discriminative objectives (e.g., AAM-Softmax) to maximize inter-speaker separation while remaining invariant to nuisance factors such as recording channel, background acoustics, and speech content.

Because of this design objective:
1. **High-Fidelity Text-to-Speech (TTS) & Voice Conversion (VC):** Modern neural vocoders (e.g., WaveNet, WaveRNN, HiFi-GAN) accurately reproduce a target speaker's vocal tract timbral characteristics, prosody, and formant structure. To an ECAPA-TDNN embedding extractor, synthetic speech bearing the target's voice characteristics produces a high cosine similarity against the enrolled voiceprint.
2. **Physical Replay Attacks:** When genuine speech from an authorized user is recorded and replayed through a loudspeaker into a capture microphone, the biometric identity in the signal *literally belongs to the enrolled user*. An SV engine accurately recognizes the speaker's identity and therefore accepts the replayed recording unless a separate anti-spoofing countermeasure detects loudspeaker distortion, room-transfer convolution, and recording-playback channel artifacts.

Consequently, speaker verification and spoofing countermeasures solve fundamentally orthogonal classification problems and must be researched and validated independently before controlled fusion.

---

## 3. Project Objectives

The overall anti-spoofing initiative for Sentinel Voice aims to build a modular countermeasure pipeline capable of detecting both:
1. **Logical Access (LA) spoofing:** AI-generated Text-to-Speech (TTS), Voice Conversion (VC), and hybrid TTS-VC speech.
2. **Physical Access (PA) spoofing:** Acoustic replay attacks re-recorded across loudspeakers and rooms.

---

## 4. Attack Categories Targeted

| Category | Mechanism | Primary Benchmark Track |
|---|---|---|
| **Bona Fide Speech** | Genuine human speech captured directly by microphone | ASVspoof 2019 LA / PA (`bonafide`) |
| **Text-to-Speech (TTS)** | Artificial speech generated directly from text prompts targeting a speaker's voice | ASVspoof 2019 LA (`A01`-`A04`, `A07`-`A12`, `A16`) |
| **Voice Conversion (VC)** | Source human or synthetic speech transformed to mimic a target speaker's timbre | ASVspoof 2019 LA (`A05`-`A06`, `A17`-`A19`; hybrid `A13`-`A15`) |
| **Replay Attacks** | Previously recorded bona fide speech played through loudspeakers | ASVspoof 2019 PA (`AA`-`CC` configurations) |
| **Deepfake / Coded Speech** | Compressed/transmitted synthetic audio in standalone settings | ASVspoof 2021 DF (future cross-domain evaluation) |

---

## 5. Strict Scope of Stage AS-1

Stage AS-1 establishes dataset readiness, governance, and reproducibility **only**:
- **Included in AS-1:**
  - Isolated `sentinelai.antispoof` Python package.
  - Official ASVspoof 2019 LA & PA protocol parsing and taxonomy mapping.
  - Dataset inspection, structural validation, and deterministic portable manifest generation.
  - Google Colab-ready YAML configuration templates (`configs/antispoof/asvspoof2019.yaml`).
  - Git exclusions preventing accidental commit of audio, archives, or weights.
  - Unit tests using synthetic WAV fixtures.
- **Explicitly Excluded from AS-1:**
  - Feature extraction pipelines (LFCC/CQCC/raw-waveform loaders).
  - Model implementation or training (LFCC-GMM, LCNN, RawNet2, AASIST).
  - Integration into existing ECAPA-TDNN enrollment, verification, database schemas, APIs, or frontend UI.
  - Automated downloading of multi-gigabyte external datasets.

---

## 6. Future Roadmap Beyond AS-1

- **Stage AS-2:** Acoustic preprocessing & feature extraction (LFCC extraction + waveform framing for Colab GPU data loaders).
- **Stage AS-3:** Baseline countermeasure training (LFCC-GMM baseline and deep neural LCNN/AASIST experiments on Google Colab GPU).
- **Stage AS-4:** Development-set calibration, held-out evaluation (EER, ROC-AUC, APCER, BPCER), and cross-dataset generalization audit on ASVspoof 2021.
- **Stage AS-5:** Controlled architectural integration behind Sentinel Voice verification gates once CM generalization meets security targets.
