# Anti-Spoofing Label Mapping Specification

This document defines the exact deterministic mapping between official ASVspoof 2019 protocol metadata and internal Sentinel Voice labels implemented in `sentinelai/antispoof/labels.py`.

---

## 1. Binary Classification Convention

| Original Protocol `KEY` | Internal `binary_label` | Internal Name | Meaning |
|---|---|---|---|
| `bonafide` | `0` | `bonafide` | Authentic human utterance |
| `spoof` | `1` | `spoof` | Manipulated, synthesized, or replayed attack |

Both the binary class (`binary_label`) and the granular attack taxonomy (`attack_subtype`), along with the original protocol values (`original_protocol_label`, `original_attack_id`), are stored as **separate fields** in protocol records and manifests.

---

## 2. Internal Attack Subtype Taxonomy

Allowed `attack_subtype` values:
- `bonafide`
- `tts`
- `voice_conversion`
- `replay`
- `unknown_spoof`

---

## 3. Official ASVspoof 2019 Mapping Tables

### Logical Access (LA) `SYSTEM_ID` Mapping

| Original `KEY` | `SYSTEM_ID` | Architecture / Algorithm Summary | Partition Presence | Internal `binary_label` | Internal `attack_subtype` |
|---|---|---|---|---|---|
| `bonafide` | `-` | Authentic human recording | Train, Dev, Eval | `0` | `bonafide` |
| `spoof` | `A01` | Neural TTS (VAE + AR LSTM-RNN + WaveNet) | Train, Dev | `1` | `tts` |
| `spoof` | `A02` | Neural TTS (VAE + AR LSTM-RNN + WORLD) | Train, Dev | `1` | `tts` |
| `spoof` | `A03` | Neural TTS (Feedforward NN + WORLD) | Train, Dev | `1` | `tts` |
| `spoof` | `A04` | Concatenative TTS (Waveform concatenation) | Train, Dev | `1` | `tts` |
| `spoof` | `A05` | Voice Conversion (VAE + WORLD) | Train, Dev | `1` | `voice_conversion` |
| `spoof` | `A06` | Voice Conversion (GMM-UBM + Spectral filtering) | Train, Dev | `1` | `voice_conversion` |
| `spoof` | `A07` | Neural TTS (LSTM-RNN + WORLD + GAN) | Eval | `1` | `tts` |
| `spoof` | `A08` | Neural TTS (AR LSTM-RNN + Neural source-filter) | Eval | `1` | `tts` |
| `spoof` | `A09` | Neural TTS (LSTM-RNN + Vocaine) | Eval | `1` | `tts` |
| `spoof` | `A10` | Neural TTS (Attention seq2seq + WaveRNN) | Eval | `1` | `tts` |
| `spoof` | `A11` | Neural TTS (Attention seq2seq + Griffin-Lim) | Eval | `1` | `tts` |
| `spoof` | `A12` | Neural TTS (WaveNet-based) | Eval | `1` | `tts` |
| `spoof` | `A13` | Hybrid TTS-VC (Moment matching NN + Waveform filtering) | Eval | `1` | `voice_conversion` |
| `spoof` | `A14` | Hybrid TTS-VC (LSTM-RNN + STRAIGHT) | Eval | `1` | `voice_conversion` |
| `spoof` | `A15` | Hybrid TTS-VC (LSTM-RNN + WaveNet) | Eval | `1` | `voice_conversion` |
| `spoof` | `A16` | Concatenative TTS (Waveform concatenation) | Eval | `1` | `tts` |
| `spoof` | `A17` | Voice Conversion (VAE + Waveform filtering) | Eval | `1` | `voice_conversion` |
| `spoof` | `A18` | Voice Conversion (i-vector / PLDA + MFCC-to-waveform) | Eval | `1` | `voice_conversion` |
| `spoof` | `A19` | Voice Conversion (GMM-UBM + Spectral filtering) | Eval | `1` | `voice_conversion` |

### Physical Access (PA) `ATTACK_ID` Mapping

| Original `KEY` | `ATTACK_ID` | Physical Access Description | Partition Presence | Internal `binary_label` | Internal `attack_subtype` |
|---|---|---|---|---|---|
| `bonafide` | `-` | Original recorded speech in simulated environment | Train, Dev, Eval | `0` | `bonafide` |
| `spoof` | `AA`–`CC` (9 combos) | Replay distance `{A,B,C}` × loudspeaker quality `{A,B,C}` | Train, Dev, Eval | `1` | `replay` |

---

## 4. Unknown Label Handling Policy

1. **Invalid Binary Keys (`KEY` not in `{bonafide, spoof}`):**
   - Strictly **rejected** (`UnknownLabelError` raised in `map_protocol_label`; recorded as an `unknown_label_rows` error in `parse_asvspoof2019_protocol`). Never coerced silently to `0` or `1`.
2. **Unrecognized Spoof Attack/System IDs (`key == "spoof"`):**
   - Default inspection/manifest mode (`strict_attack_id=False`): assigns `binary_label = 1`, `attack_subtype = "unknown_spoof"`, preserves `original_attack_id`, and emits an explicit audit warning so unknown attacks are never mislabeled as `tts`, `voice_conversion`, or `replay`.
   - Strict mode (`--strict-attack-id` / `strict_attack_id=True`): raises `UnknownLabelError` and fails validation.

---

## 5. Mapping Limitations

1. **Hybrid TTS-VC Attacks (`A13`, `A14`, `A15`):** In ASVspoof 2019 LA, `A13`–`A15` pass TTS acoustic output through Voice Conversion models/vocoders. Because our unified schema collapses each utterance to a single primary `attack_subtype`, these three systems map to `voice_conversion`, while `original_attack_id` (`A13`–`A15`) remains intact for granular error analysis in Stage AS-4.
2. **Cross-Dataset Extension (`ASVspoof 2021`):** Evaluation trials from external/future corpora (e.g., ASVspoof 2021 DF) may introduce novel attack generators not listed in `A01`–`A19`; those must be registered explicitly or tracked under `unknown_spoof`.
