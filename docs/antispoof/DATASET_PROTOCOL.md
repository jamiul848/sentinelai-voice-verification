# ASVspoof 2019 Protocol Specification & Path Resolution

**Sources Checked:** December 6, 2026 (`https://www.asvspoof.org/index2019.html`)

---

## 1. Official Protocol File Formats

ASVspoof 2019 Countermeasure (CM) protocols are ASCII space-delimited `.txt` files containing **5 columns per non-empty row**. No header row is present.

### Logical Access (LA) Format
Files:
- `ASVspoof2019_LA_cm_protocols/ASVspoof2019.LA.cm.train.trn.txt`
- `ASVspoof2019_LA_cm_protocols/ASVspoof2019.LA.cm.dev.trl.txt`
- `ASVspoof2019_LA_cm_protocols/ASVspoof2019.LA.cm.eval.trl.txt`

Schema:
```text
SPEAKER_ID  AUDIO_FILE_NAME  -  SYSTEM_ID  KEY
```
Examples:
```text
LA_0079 LA_T_1138215 - - bonafide
LA_0039 LA_E_2834763 - A11 spoof
```
- **Col 1 (`SPEAKER_ID`):** Speaker code (e.g., `LA_0079`).
- **Col 2 (`AUDIO_FILE_NAME`):** Stem of the audio file without extension (stored as `protocol_id`).
- **Col 3 (`-`):** Unused placeholder hyphen matching PA column count.
- **Col 4 (`SYSTEM_ID`):** Attack generator identifier (`A01`–`A19`) for `spoof`, or `-` for `bonafide`.
- **Col 5 (`KEY`):** Ground-truth binary class (`bonafide` or `spoof`).

### Physical Access (PA) Format
Files:
- `ASVspoof2019_PA_cm_protocols/ASVspoof2019.PA.cm.train.trn.txt`
- `ASVspoof2019_PA_cm_protocols/ASVspoof2019.PA.cm.dev.trl.txt`
- `ASVspoof2019_PA_cm_protocols/ASVspoof2019.PA.cm.eval.trl.txt`

Schema:
```text
SPEAKER_ID  AUDIO_FILE_NAME  ENVIRONMENT_ID  ATTACK_ID  KEY
```
Examples:
```text
PA_0079 PA_T_0000001 aaa - bonafide
PA_0001 PA_E_0000002 R01M01 AA spoof
```
- **Col 1 (`SPEAKER_ID`):** Speaker identifier (`PA_XXXX`).
- **Col 2 (`AUDIO_FILE_NAME`):** Stem of the audio file (`PA_T_...`, `PA_D_...`, `PA_E_...`).
- **Col 3 (`ENVIRONMENT_ID`):** Room/reverberation/distance acoustic environment code (`aaa`–`ccc` / environment string or `-`).
- **Col 4 (`ATTACK_ID`):** Replay configuration code (`AA`–`CC`) for `spoof`, or `-` for `bonafide`.
- **Col 5 (`KEY`):** Ground-truth binary class (`bonafide` or `spoof`).

> **Critical Rule:** `sentinelai.antispoof.protocol` **never** infers labels or partitions from filename prefixes (`LA_T_`, `PA_E_`, etc.). All labels come strictly from parsed official protocol metadata.

---

## 2. Audio Path Resolution

1. If `--dataset-dir` contains `ASVspoof2019_<TRACK>_cm_protocols/`, it is used directly as `<track_root>`.
2. Otherwise, if `<dataset-dir>/<TRACK>/ASVspoof2019_<TRACK>_cm_protocols/` exists, `<track_root>` resolves to `<dataset-dir>/<TRACK>`.
3. For each partition (`train`, `dev`, `eval`), `AUDIO_FILE_NAME` resolves inside `<track_root>/ASVspoof2019_<TRACK>_<partition>/flac/<AUDIO_FILE_NAME>.flac` (with `.wav` or fallback stem detection for test fixtures and format reporting).
4. Generated manifests always store `audio_path` as a **POSIX relative path** from `<track_root>` (never personal absolute machine paths).

---

## 3. Partition Handling & Leakage Prevention

- Official partition files (`train`, `dev`, `eval`) are preserved verbatim without re-shuffling or merging.
- **Identifier Uniqueness:** Within-partition and cross-partition `protocol_id` collisions are explicitly checked and fail validation.
- **Speaker Disjointness:** Official ASVspoof 2019 LA and PA protocols allocate mutually disjoint speaker cohorts across `train` (20), `dev` (20), and `eval` (67). `ASVspoofValidator` enforces speaker disjointness by default for ASVspoof 2019, while providing `--allow-speaker-overlap` for future multi-split datasets whose official design does not guarantee speaker disjointness across all subsets.

---

## 4. Malformed, Unknown, and Missing Record Reporting

The parser and inspector **never silently drop** erroneous rows:
- Rows with $\neq 5$ whitespace-delimited tokens or missing IDs are recorded in `malformed_protocol_rows` with exact line numbers and raw text.
- Rows with invalid binary keys or wrong column order are recorded in `unknown_label_rows`.
- Duplicate `AUDIO_FILE_NAME` occurrences are logged in `duplicate_protocol_ids`.
- Protocol entries lacking matching audio files on disk are recorded in `missing_audio_files` (and flagged as `missing_audio` in manifests).
- 0-byte or SoundFile-unreadable files are logged in `unreadable_audio_files`.
- Unreferenced audio files on disk (in full-dataset inspection mode) are reported in `unreferenced_audio_files`.

Any validation or integrity error causes `inspect_asvspoof.py` and `validate_dataset.py` to exit with status code `1`.
