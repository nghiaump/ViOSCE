"""Three separate versions (dataset · patient simulator · kit). Changing a patient prompt, the routing code, the simulator data tables or the patient
model is a new SIMULATOR_VERSION; results obtained with different simulator versions are not comparable."""

KIT_VERSION = "2.0.1"
SIMULATOR_VERSION = "cert-2"
DATASET_VERSION = "2.0.1"
DATASET_REPO = "nghiaump/ViOSCE"

# sha256 of the dataset files the kit reads. A mismatch is reported by `viosce check`; runs on a different snapshot are marked "custom".
DATASET_FILES = {
    "profiles/dev.jsonl": "cfa52fcebcacf5d4757d379a867e5081585eb3d4a4c0a204e6286bf54182cc56",
    "profiles/dev_metadata.jsonl": "796eb45cb033aec988baadbe2adaddb38bb2a02e2c73f168d4f23c730c01c102",
    "data/diseases.jsonl": "9eadcf51147fe0a1a0b31c3a170f4ddbe28a55ab62567d80029a747999c8dcbe",
    "data/disease_names.jsonl": "e688efb9c74419ab080725cd985706bc8cf2eff9434999515033a7edeea14dfc",
    "data/question_sets.jsonl": "29bc2ea599722f967a1317964df13e9d3719064c99c77a7d8d48d091a083a928",
    "data/questions.jsonl": "b93859fb8c94f806c406912bd8ccb316e04310dda895df9f8cbc2afda6696eee",
    "data/symptoms.jsonl": "c487f8cc387e60a356450aaac61b5d645ae123f8a0fc39d98be9a628aabe3899",
    "data/symptom_names.jsonl": "1b03981ea560f943d90dc3f7cde11acd64ac4b2a47a9438af2dff0d95a8e8889",
    "evaluate.py": "64c6745fb4d9453ece7db4356c10a6c313c53c8047244366bb08c457b5bdc025",
}

# sha256 of the simulator files shipped in this kit (checked by `viosce check`).
SIMULATOR_FILES = {
    "patient/engine.py": "470b9c09e42b88d5d0db4ee7122e3d127f2c0288e84a36be0bb0c3ff2b7955d0",
    "patient/r10l3.py": "8ea8c0e5a1aca7b0884c2c3c9c100f1376328ec1135594a6f4f31f0698aefd66",
    "patient/cert.py": "77c3f8afbaaa936d491397be294998fa1042f417ee9e5126954e87fc1088e1cc",
    "patient/cert2.py": "854b884d12a2b6195558fa1b7b8b689c2ca090f9bca738892515963521a7feb0",
    "patient/text.py": "fa7010e47946f9c7202cdc62bd7f5aaf020136fa48725d126614645dbb6d535a",
    "patient/data/sim_r10L-2.json": "ef43bbc57f4c0f0036354e71004bee3f4681869983a5c5d524a811334f420b45",
    "patient/data/diac_vi.json": "6b2d32910d71e0cdf0674f46d311ee4931030ad9a6aa1f5a4ab5f28f2c65c353",
}

# The official patient, hosted by the maintainers for users without a 24 GB GPU (best effort; key from the ViOSCE Playground Space).
HOSTED_PATIENT = {"base_url": "https://viosce-api.pentium.ink/v1", "model": "viosce-patient",
                  "keys": "https://huggingface.co/spaces/nghiaump/ViOSCE-playground"}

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
