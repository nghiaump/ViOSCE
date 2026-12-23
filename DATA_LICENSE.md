# Data licence

Copyright (c) 2026 Dai-Nghia Nguyen.

The code in this repository (`kit/`, `evaluate.py`) is licensed under Apache-2.0 (`LICENSE`).

The ViOSCE data is not part of that licence. The dataset (https://huggingface.co/datasets/nghiaump/ViOSCE) — catalog, question bank, patient profiles, metadata — is released under
**CC BY 4.0**, except the ICD-11 fields of the diseases table, which are reproduced from the WHO ICD-11 MMS under **CC BY-ND 3.0 IGO**. The same CC BY 4.0
terms apply to the files of this repository that are derived from the dataset:

* `leaderboard/leaderboard.json` and `leaderboard/dev_per_case.jsonl` (published scores);
* the JSON files in `kit/src/viosce/patient/data/` (symptom-linking keys, symptom synonyms, lay-term list, tone map and diacritics table used by the patient simulator).

Access to the patient profiles requires accepting the dataset's access conditions on the Hugging Face Hub (not for clinical decisions; do not
redistribute profiles without the canary string; do not train on the profiles and then report scores; cite the benchmark).
