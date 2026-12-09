# ASVspoof Dataset Guide & Manual Placement Instructions

**Official Documentation Sources (Checked December 6, 2026):**
- ASVspoof Challenge Portal: `https://www.asvspoof.org/`
- ASVspoof 2019 Challenge Page: `https://www.asvspoof.org/index2019.html`
- ASVspoof 2021 Challenge Page: `https://www.asvspoof.org/index2021.html`

> **Note:** Official dataset downloads are hosted by the organizers via their official portals (such as Edinburgh DataShare / Zenodo / challenge pages linked from `asvspoof.org`). Do **not** rely on unverified third-party mirrors or attempt automated bulk downloads in AS-1.

---

## 1. Preparation Priority: Which Dataset Comes First?

1. **First Priority — ASVspoof 2019 Logical Access (LA):** Prepare LA first to inspect, validate, and build manifests for TTS and VC detection.
2. **Second Priority — ASVspoof 2019 Physical Access (PA):** Prepare PA independently to cover acoustic replay presentation attacks.
3. **Future Generalization Resource — ASVspoof 2021 (LA, PA, DF):** Documented now for future unseen channel, codec, and deepfake evaluation. **Never use evaluation partitions as training data.**

---

## 2. Dataset Specifications

### A. ASVspoof 2019 Logical Access (LA)
- **Attack Domain:** Synthetic speech (**TTS** and **Voice Conversion [VC]**). **Note:** LA does *not* contain replay attacks.
- **Base Corpus:** VCTK corpus (107 speakers: 46 male, 61 female; 16 kHz, 16-bit FLAC).
- **Official Partitions & Counts (per ASVspoof 2019 official challenge statistics):**
  - **Train:** 20 speakers (8M / 12F) — 2,580 `bonafide` + 22,800 `spoof` utterances (Known attacks `A01`-`A06`).
  - **Dev:** 20 speakers (8M / 12F) — 2,548 `bonafide` + 22,296 `spoof` utterances (Known attacks `A01`-`A06`).
  - **Eval:** 67 speakers (30M / 37F) — 7,355 `bonafide` + 63,882 `spoof` utterances (Total 71,237 trials; largely unseen attacks `A07`-`A19`).
- **Protocols:** `ASVspoof2019_LA_cm_protocols/ASVspoof2019.LA.cm.{train.trn,dev.trl,eval.trl}.txt`
- **Audio Directories:** `ASVspoof2019_LA_{train,dev,eval}/flac/*.flac`

### B. ASVspoof 2019 Physical Access (PA)
- **Attack Domain:** Acoustic **replay presentation attacks** simulated across physical rooms, reverberation times ($T_{60}$), distances, and loudspeaker qualities.
- **Base Corpus:** VCTK corpus (same speaker split design as LA: 20 train / 20 dev / 67 eval).
- **Official Partitions & Counts:**
  - **Train:** 5,400 `bonafide` + 48,600 `spoof` utterances.
  - **Dev:** 5,400 `bonafide` + 24,300 `spoof` utterances.
  - **Eval:** 29,700 `bonafide` + 105,300 `spoof` utterances (Total 135,000 trials).
- **Metadata Columns:** Includes `ENVIRONMENT_ID` (room acoustic simulation code) and `ATTACK_ID` (playback/recording geometry & loudspeaker quality `AA`-`CC`, or `-` for `bonafide`).
- **Protocols:** `ASVspoof2019_PA_cm_protocols/ASVspoof2019.PA.cm.{train.trn,dev.trl,eval.trl}.txt`
- **Audio Directories:** `ASVspoof2019_PA_{train,dev,eval}/flac/*.flac`

### C. ASVspoof 2021 (LA, PA, and DF) — Future Generalization Resource
ASVspoof 2021 provides **evaluation-only** benchmarks (no new training set; models train on ASVspoof 2019):
- **LA (2021):** TTS and VC attacks transmitted across real telephony and VoIP channels with varying narrowband/wideband codecs (PSTN, G.711, Opus, etc.).
- **PA (2021):** Real physical-space replay attacks (replacing pure acoustic simulation) with diverse playback/capture devices and microphones.
- **DF (2021 — Deepfake):** Standalone synthetic/manipulated speech compressed using lossy audio codecs (e.g., MP3, AAC) without an ASV evaluation loop (evaluated via standalone EER).

> **Strict Rule:** ASVspoof 2021 evaluation data must **never** be used as training data.

---

## 3. Storage & Hardware Considerations

| Resource | Approximate Extracted Size | Recommended Workflow |
|---|---|---|
| **ASVspoof 2019 LA** | ~7–8 GB | Place locally for AS-1 validation or upload compressed archive to Google Drive for Colab GPU training. |
| **ASVspoof 2019 PA** | ~20–25 GB | Inspect locally in subsets (`--max-samples`) if laptop disk space is constrained; train on Colab GPU. |
| **ASVspoof 2021 (Eval Tracks)** | > 40 GB combined | Reserve strictly for Stage AS-4 cross-domain generalization tests on Colab/cloud storage. |

Because deep countermeasure training (LCNN, AASIST) requires GPU acceleration not available on a local laptop, Stage AS-2/AS-3 training will run on **Google Colab GPU**, unpacking datasets directly onto local Colab ephemeral VM storage (`/content/`) from Google Drive archives to maximize I/O throughput.

---

## 4. Manual Dataset Placement Instructions

After manually downloading the official archive(s) from the links referenced on `https://www.asvspoof.org/index2019.html`, extract them under `datasets/antispoof/` (which is excluded from Git tracking via `.gitignore`):

```text
datasets/
└── antispoof/
    ├── .gitkeep
    └── ASVspoof2019/
        ├── LA/
        │   ├── ASVspoof2019_LA_cm_protocols/
        │   │   ├── ASVspoof2019.LA.cm.train.trn.txt
        │   │   ├── ASVspoof2019.LA.cm.dev.trl.txt
        │   │   └── ASVspoof2019.LA.cm.eval.trl.txt
        │   ├── ASVspoof2019_LA_train/flac/*.flac
        │   ├── ASVspoof2019_LA_dev/flac/*.flac
        │   └── ASVspoof2019_LA_eval/flac/*.flac
        └── PA/
            ├── ASVspoof2019_PA_cm_protocols/
            │   ├── ASVspoof2019.PA.cm.train.trn.txt
            │   ├── ASVspoof2019.PA.cm.dev.trl.txt
            │   └── ASVspoof2019.PA.cm.eval.trl.txt
            ├── ASVspoof2019_PA_train/flac/*.flac
            ├── ASVspoof2019_PA_dev/flac/*.flac
            └── ASVspoof2019_PA_eval/flac/*.flac
```

You may pass either `datasets/antispoof/ASVspoof2019` or a specific track folder (`.../LA` or `.../PA`) to `--dataset-dir` when running the CLI tools.
