# Anti-Spoofing Future Model Development & Experiment Plan

> **IMPORTANT STAGE AS-1 NOTICE:** Stage AS-1 is strictly restricted to research and dataset preparation. **No anti-spoofing model is implemented, trained, or evaluated during AS-1**, and no performance claims exist yet.

This document specifies the structured research methodology to be executed in subsequent stages (**AS-2 through AS-4**) once the datasets prepared in AS-1 are placed and validated.

---

## Planned 9-Phase Experimental Protocol

### 1. Acoustic Preprocessing & LFCC Feature Extraction (Stage AS-2)
- Standardize waveforms to 16 kHz mono PCM, deterministic framing (or fixed-duration truncation/padding for batching without distorting high-frequency spoofing cues).
- Implement **Linear Frequency Cepstral Coefficients (LFCC)** extraction (preserving linear high-frequency resolution above 4 kHz critical for detecting vocoder and loudspeaker replay artifacts) alongside raw-waveform frontends for end-to-end architectures.

### 2. Classical Baseline: LFCC-GMM (Stage AS-3A)
- Train separate Gaussian Mixture Models (GMMs) on `bonafide` and `spoof` LFCC frames using `ASVspoof2019.LA.cm.train` (and independently `PA.cm.train`).
- Score utterances using log-likelihood ratios ($\Lambda(\mathbf{X}) = \log p(\mathbf{X}|\text{GMM}_{\text{bonafide}}) - \log p(\mathbf{X}|\text{GMM}_{\text{spoof}})$).
- Establishes an interpretable, reproducible baseline against which deep neural models must demonstrate statistically significant EER reduction.

### 3. Deep Learning Architectures: LCNN and AASIST (Stage AS-3B)
- **LCNN (Light Convolutional Neural Network):** Uses Max-Feature-Map (MFM) activations over LFCC / log-power spectrograms to suppress redundant acoustic activations.
- **AASIST (Audio Anti-Spoofing using Integrated Spectro-Temporal Graph Attention Networks):** Operates directly on raw 16 kHz waveforms using a RawNet2-style SincConv frontend and heterogeneous graph attention layers capturing cross-spectral/temporal spoofing artifacts.

### 4. Google Colab GPU Training Workflow
- Utilize the portable config `configs/antispoof/asvspoof2019.yaml` (`device_preference: auto` resolving to CUDA T4/A100 on Colab).
- Mount Google Drive solely for reading dataset archives and persisting checkpoints (`checkpoints/`), copying uncompressed audio to local Colab VM SSD (`/content/`) prior to epoch loops to avoid Drive FUSE I/O bottlenecks.

### 5. Development-Set Threshold Selection & Calibration
- Calibrate operating thresholds strictly on `dev` partitions (`ASVspoof2019.{LA,PA}.cm.dev.trl.txt`) by locating the Equal Error Rate point or minimizing Bayes risk for target biometric gates.
- Freeze calibrated thresholds prior to touching `eval` partitions.

### 6. Held-Out Evaluation
- Perform blind evaluation on `ASVspoof2019.LA.cm.eval.trl.txt` (unseen `A07`–`A19` attacks) and `ASVspoof2019.PA.cm.eval.trl.txt` (unseen speakers and physical configurations).
- Perform cross-domain generalization stress tests on **ASVspoof 2021 LA, PA, and DF** without any fine-tuning on 2021 eval audio.

### 7. Standard Biometric & Countermeasure Metrics
- **EER (Equal Error Rate):** Primary threshold-free discrimination metric ($\text{APCER} = \text{BPCER}$).
- **ROC-AUC:** Overall score ranking quality across operating points.
- **APCER (Attack Presentation Classification Error Rate):** Proportion of spoof attacks falsely accepted as bona fide at the frozen dev threshold.
- **BPCER (Bona Fide Presentation Classification Error Rate):** Proportion of genuine speech falsely rejected as spoof.
- **min t-DCF (minimum normalized tandem Detection Cost Function):** Measured when pairing the countermeasure with the frozen Sentinel Voice ECAPA-TDNN ASV system in Stage AS-5.

### 8. Attack-Specific Diagnostic Analysis
- Stratify APCER and EER per `original_attack_id` (`A07`–`A19` in LA; environment/loudspeaker tuples in PA) and per `attack_subtype` (`tts`, `voice_conversion`, `replay`) using preserved manifest metadata to identify high-risk blind spots (e.g., neural source-filter or waveform concatenation attacks).

### 9. Reproducibility & Experiment Tracking
- Lock random seeds (`seed: 42`, `deterministic_cudnn: true`) via `configs/antispoof/asvspoof2019.yaml`.
- Version exact dataset manifest SHA-256 checksums, YAML configs, training git commit hash, loss curves, and frozen checkpoint metadata per experiment run.
