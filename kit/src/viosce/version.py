"""Three separate versions (dataset · patient simulator · kit). Changing a patient prompt, the routing code, the simulator data tables or the patient
model is a new SIMULATOR_VERSION; results obtained with different simulator versions are not comparable."""

KIT_VERSION = "0.11.1"
SIMULATOR_VERSION = "r10L-2"
DATASET_VERSION = "0.11.1-preview"                     # the dataset release that carries this kit; profile pins = snapshot 0.11.0-preview
DATASET_REPO = "nghiaump/ViOSCE"

# sha256 of the dataset files the kit reads (from the dataset's SHA256SUMS). A mismatch is reported by `viosce check`; runs on a different
# snapshot are marked "custom". The seven files read since 0.9.7 are byte-identical in 0.9.10; the two symptom tables are read by the experimental
# patient guard (`--guard v3`) to tell symptom names from disease names.
DATASET_FILES = {
    "profiles/dev.jsonl": "c6385190a10746c9c95809bbe823df072a23c5104feda33933027f6f94ddf62b",
    "profiles/dev_metadata.jsonl": "d9ed56f50827b279a3cb7eab1bcbbdc74984d697894f74cc02aa351b78924c7c",
    "data/diseases.jsonl": "4e05767ff3989dfebf26520ff38d6d2416d3a31d329996bd6293795b670296d6",
    "data/disease_names.jsonl": "e688efb9c74419ab080725cd985706bc8cf2eff9434999515033a7edeea14dfc",
    "data/question_sets.jsonl": "baf01256d1bc19ea77dea91232124c13ebe15f9c195fd6bc5c5dd4b0446ca85d",
    "data/questions.jsonl": "6895f210230e3dc61ceb6c4d4ebbed4d3f9918b88a2aa14a5e0e96f5adea4184",
    "data/symptoms.jsonl": "29829fd47c9f9aa2860a72a9a93b9d39b17ce2ca2e0cb88848ea3b854dc76c33",
    "data/symptom_names.jsonl": "1b03981ea560f943d90dc3f7cde11acd64ac4b2a47a9438af2dff0d95a8e8889",
    "evaluate.py": "64c6745fb4d9453ece7db4356c10a6c313c53c8047244366bb08c457b5bdc025",
}

# sha256 of the simulator files shipped in this kit (checked by `viosce check`).
SIMULATOR_FILES = {
    "patient/engine.py": "470b9c09e42b88d5d0db4ee7122e3d127f2c0288e84a36be0bb0c3ff2b7955d0",
    "patient/data/sim_r10L-2.json": "ef43bbc57f4c0f0036354e71004bee3f4681869983a5c5d524a811334f420b45",
}

# The official patient. Any other model / quantisation / server / decoding ⇒ the run is labelled "custom" (it still runs).
OFFICIAL_PATIENT = {
    "model_repo": "cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit",
    "model_revision": "5c5db8a7",
    "model_desc": "Gemma 4 26B-A4B-it, AWQ 4-bit",
    "server": "vLLM 0.19.1",
    "max_model_len": 8192,
    "temperature": 0.0,
    "choice_decoding": "structured_outputs",
    "simulator_variant": "default",
}

MAX_QUESTIONS = 50
MAX_IDS = 30
