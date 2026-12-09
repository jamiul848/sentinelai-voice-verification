# Sentinel Voice: Evaluation Artifact Inventory & Provenance Ledger

**Document ID:** `SVR-INV-2026-FINAL`  
**Repository:** `E:\sentinelai-voice-verification`  
**Audit Date:** November 13, 2026  
**Auditor:** Sentinel Voice AI Research & Engineering Team  
**Verification Standard:** NIST SRE / VoxSRC Metric Learning Audit  

---

## 1. Executive Summary

This inventory documents all evaluation artifacts, datasets, trial manifests, embeddings, similarity scores, performance reports, graphs, and tables across the Sentinel Voice repository. Every artifact has been inspected for authentic real-data provenance (`REAL_ECAPA_INFERENCE`), ensuring full scientific integrity for final-year project documentation, academic defense, and research publication.

---

## 2. Core Evaluation Artifact Inventory

| Evaluation Artifact | Found | Real Data Verified | Output Location | Notes & Verification Details |
|---|---|---|---|---|
| **Dataset Manifest (Dev)** | Yes | Yes (100% Real) | `reports/evaluation/real_inference/embedding_manifest_dev.csv` | 2,703 FLAC audio files from LibriSpeech `dev-clean` (40 speakers, 5h 23m 16s). |
| **Dataset Manifest (Test)** | Yes | Yes (100% Real) | `reports/evaluation/real_inference/embedding_manifest_test.csv` | 2,372 FLAC audio files from LibriSpeech `test-clean` (36 speakers, 4h 47m 45s). |
| **Trial Manifest & Scores (Dev)** | Yes | Yes (100% Real) | `outputs/evaluation/dev/scores.csv` | 2,983 verification trials (2,583 genuine, 400 impostor) with cosine similarity scores. |
| **Trial Manifest & Scores (Test)** | Yes | Yes (100% Real) | `outputs/evaluation/test/scores.csv` | 2,624 verification trials (2,264 genuine, 360 impostor) with cosine similarity scores. |
| **ECAPA Embeddings (Dev)** | Yes | Yes (100% Real) | `outputs/evaluation/dev/embeddings/*.npz` | 2,703 individual `.npz` files containing 192-dim float32 L2-normalized embeddings. |
| **ECAPA Embeddings (Test)** | Yes | Yes (100% Real) | `outputs/evaluation/test/embeddings/*.npz` | 2,372 individual `.npz` files containing 192-dim float32 L2-normalized embeddings. |
| **ROC Data & Visualizations** | Yes | Yes (100% Real) | `reports/evaluation/graphs/roc_curve.png`<br>`reports/evaluation/graphs/roc_curve.svg` | ROC-AUC = 0.999601 on test-clean, 0.999546 on dev-clean; 300 DPI PNG & vector SVG. |
| **DET Curve Visualizations** | Yes | Yes (100% Real) | `reports/evaluation/graphs/det_curve.png`<br>`reports/evaluation/graphs/det_curve.svg` | Normal deviate (probit) scale DET plot; Diagnostic EER = 0.56% on test-clean. |
| **Confusion Matrix Data & Plots** | Yes | Yes (100% Real) | `reports/evaluation/graphs/confusion_matrix_heatmap.png`<br>`reports/evaluation/tables/table3_confusion_matrix.*` | TP=2,241, FN=23, FP=1, TN=359 at calibrated threshold $\theta^* = 0.405898$. |
| **Threshold Calibration Report** | Yes | Yes (100% Real) | `reports/evaluation/calibrated_threshold.json`<br>`reports/evaluation/tables/table4_threshold_calibration.*` | Calibrated threshold $\theta^* = 0.405898$ on dev; operational policy $\theta = 0.425000$. |
| **Bootstrap Confidence Intervals** | Yes | Yes (100% Real) | `reports/evaluation/robustness/confidence_intervals.json`<br>`reports/evaluation/graphs/bootstrap_confidence_intervals.*` | 1,000 speaker-cluster dyadic bootstrap iterations; 95% CI for Accuracy: [98.46%, 99.63%]. |
| **Random Seed Stability Data** | Yes | Yes (100% Real) | `reports/evaluation/robustness/random_seed_results.csv`<br>`reports/evaluation/tables/table5_robustness_analysis.*` | 5 evaluation seeds (42, 123, 456, 789, 2026); Accuracy standard deviation < 0.10%. |
| **Enrollment Sensitivity Data** | Yes | Yes (100% Real) | `reports/evaluation/robustness/enrollment_count_results.csv`<br>`reports/evaluation/graphs/enrollment_sensitivity_chart.*` | Comparison of $K=1, 2, 3$ enrollment samples demonstrating 23.3% FRR reduction. |
| **Threshold Sensitivity Curve** | Yes | Yes (100% Real) | `reports/evaluation/robustness/threshold_sensitivity.csv`<br>`reports/evaluation/graphs/threshold_sensitivity_curve.*` | 99-point threshold sweep from 0.21 to 0.70 showing stable operating plateau [0.35, 0.45]. |
| **Inference Latency Profile** | Yes | Yes (100% Real) | `reports/evaluation/tables/table6_latency_analysis.*`<br>`reports/evaluation/graphs/inference_latency_breakdown.*` | Measured on 10 LibriSpeech FLAC files: Preprocessing 174.56ms, ECAPA 3,576.67ms, Cosine 0.05ms. |
| **Model Paradigm Comparison** | Yes | Yes (100% Real) | `reports/evaluation/tables/table7_model_comparison.*`<br>`reports/evaluation/graphs/model_architecture_comparison.*` | ECAPA-TDNN metric learning vs closed-set tabular models (Logistic Regression / Random Forest). |

---

## 3. Publication Graphs Directory (`reports/evaluation/graphs/`)

All 10 research figures are available in both high-resolution bitmap (300 DPI PNG) and scalable vector graphics (SVG) formats:

1. `roc_curve.png` & `.svg` — Receiver Operating Characteristic with AUC annotation ($0.999601$).
2. `det_curve.png` & `.svg` — Detection Error Tradeoff on normal deviate (probit) scale.
3. `confusion_matrix_heatmap.png` & `.svg` — Annotated binary confusion matrix heatmap (2,624 trials).
4. `precision_recall_curve.png` & `.svg` — High-sensitivity Precision-Recall curve ($AP = 0.999902$).
5. `far_frr_curve.png` & `.svg` — FAR and FRR error trade-off curves highlighting $\theta^* = 0.405898$ and $\theta = 0.425000$.
6. `threshold_sensitivity_curve.png` & `.svg` — Dual-axis accuracy and error rate plot across thresholds $[0.21, 0.70]$.
7. `enrollment_sensitivity_chart.png` & `.svg` — Multi-bar comparison of $K=1, 2, 3$ enrollment samples.
8. `bootstrap_confidence_intervals.png` & `.svg` — Forest plot of 1,000 speaker-cluster dyadic bootstrap 95% CIs.
9. `model_architecture_comparison.png` & `.svg` — Paradigm comparison diagram (Metric Learning vs Closed-Set Classifiers).
10. `inference_latency_breakdown.png` & `.svg` — Pipeline component execution latency and hardware acceleration chart.

---

## 4. Result Tables Directory (`reports/evaluation/tables/`)

All 7 publication-standard tables are formatted and exported in three parallel formats (CSV, Markdown, and Microsoft Excel XLSX):

1. `table1_dataset_statistics` (.csv, .md, .xlsx) — Complete LibriSpeech corpus breakdown (76 speakers, 5,075 clips, 10h 11m 02s).
2. `table2_verification_performance` (.csv, .md, .xlsx) — Comprehensive metrics on `dev-clean` and `test-clean` partitions.
3. `table3_confusion_matrix` (.csv, .md, .xlsx) — Detailed binary confusion matrix with sensitivity and error rates.
4. `table4_threshold_calibration` (.csv, .md, .xlsx) — Policy comparison across 4 operating thresholds (0.35, 0.405898, 0.425, 0.50).
5. `table5_robustness_analysis` (.csv, .md, .xlsx) — Synthesis of bootstrap CIs, 5-seed stability, and enrollment sample counts.
6. `table6_latency_analysis` (.csv, .md, .xlsx) — Detailed latency benchmarking and Real-Time Factor (RTF) analysis.
7. `table7_model_comparison` (.csv, .md, .xlsx) — Architectural comparison of ECAPA-TDNN vs Logistic Regression & Random Forest.

---

## 5. Artifact Provenance Classification Summary

| Category | Count | Status | Notes |
|---|---|---|---|
| `REAL_ECAPA_INFERENCE` | 5,075 Embeddings + 5,607 Scores | Verified Authentic | Real forward-pass execution of `speechbrain/spkrec-ecapa-voxceleb`. |
| `SYNTHETIC_DEMO` | 0 Active (Legacy Archived) | Quarantined | Phase 5C mock Gaussian generator superseded by real inference in Phase 5E. |
| `MOCKED_TEST` | 4 Test Suites | Active CI/CD Fixtures | Used exclusively in automated tests (`tests/api/`, `tests/unit/`). |
| `HISTORICAL_RESULT_UNVERIFIED` | 2 Draft Files | Reconciled | Replaced by rigorous empirical measurements in this audit. |
| `OPERATIONAL_PRODUCTION_EVENT` | 1 Table (`verification_logs`) | Active Database | Production database logs confirming live system operation in Phase 8E. |
| `UNVERIFIED_RESULT` | 0 | None Remaining | All reported figures traced directly to underlying calculation files. |

---

## 6. Missing Artifacts and Action Plan

During the audit, all core speaker verification evaluation artifacts were successfully identified or generated from real inference data. No essential research artifacts are missing. 

However, for extended future research beyond clean speech verification, the following optional benchmark artifacts could be generated:
1. **Noisy Speech Evaluation (Noisy LibriSpeech / MUSAN):**
   - *Requirement:* Additive noise injection (babble, ambient, music) across SNRs (0 dB, 5 dB, 10 dB, 15 dB).
   - *Action Plan:* Run `scripts/evaluate_noise_robustness.py` using the MUSAN noise corpus to evaluate degradation.
2. **Anti-Spoofing & Deepfake Detection Benchmark (ASVspoof 2021):**
   - *Requirement:* Synthetic voice attack dataset (TTS, voice conversion).
   - *Action Plan:* Integrate a dedicated front-end countermeasure model (e.g. RawNet2 / AASIST) alongside ECAPA-TDNN.

