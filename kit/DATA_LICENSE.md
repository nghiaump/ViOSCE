# Data licence

This directory contains the evaluation **code** of ViOSCE, licensed under Apache-2.0 (see `LICENSE`).

The ViOSCE **data** (catalog, question bank, patient profiles, metadata) is not part of this licence. It is released under **CC BY 4.0**, except the
ICD-11 fields, which are reproduced from the WHO ICD-11 MMS under **CC BY-ND 3.0 IGO**. See the dataset card and `LICENSE` of the dataset repository:
https://huggingface.co/datasets/nghiaump/ViOSCE

`src/viosce/patient/data/sim_r10L-*.json` (symptom-linking keys, symptom synonyms, lay-term list, tone map used by the patient simulator) is derived
from the same ViOSCE resources and is distributed under the same CC BY 4.0 terms as the dataset.

Access to the profiles requires accepting the dataset's access conditions on the Hugging Face Hub (not for clinical decisions; do not redistribute
profiles without the canary; do not train on the profiles and then report scores; cite the benchmark).
