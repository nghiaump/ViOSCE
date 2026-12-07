"""Three separate versions (dataset · patient simulator · kit). Changing a patient prompt, the routing code, the simulator data tables or the patient
model is a new SIMULATOR_VERSION; results obtained with different simulator versions are not comparable."""

KIT_VERSION = "1.5.1"
SIMULATOR_VERSION = "r10L-2"
DATASET_VERSION = "1.5.1"                             # the dataset release that carries this kit; data files identical to 1.0.0 (same pins below); 1.2.0 adds play mode on the Playground, 1.2.1 fixes its sign-in, 1.3.0 adds GRACE's reference result after each game, 1.3.1 documents the checks on GRACE's lead, 1.3.2 corrects their wording, 1.3.3 states the sources precisely, 1.4.0 is the validation freeze (2026-12-04), 1.5.0 publishes the official leaderboard run on 1.4.0, 1.5.1 makes the hosted patient return the same answer to an identical request
DATASET_REPO = "nghiaump/ViOSCE"

# sha256 of the dataset files the kit reads (from the dataset's SHA256SUMS). A mismatch is reported by `viosce check`; runs on a different
# snapshot are marked "custom". The seven files read since 0.9.7 are byte-identical in 0.9.10; the two symptom tables are read by the experimental
# patient guard (`--guard v3`) to tell symptom names from disease names.
DATASET_FILES = {
    "profiles/dev.jsonl": "c957cfcd946a667cea0d8c7b98751780e6394da56dfa97315e7a861c4d20c937",
    "profiles/dev_metadata.jsonl": "d9ed56f50827b279a3cb7eab1bcbbdc74984d697894f74cc02aa351b78924c7c",
    "data/diseases.jsonl": "9eadcf51147fe0a1a0b31c3a170f4ddbe28a55ab62567d80029a747999c8dcbe",
    "data/disease_names.jsonl": "e688efb9c74419ab080725cd985706bc8cf2eff9434999515033a7edeea14dfc",
    "data/question_sets.jsonl": "29bc2ea599722f967a1317964df13e9d3719064c99c77a7d8d48d091a083a928",
    "data/questions.jsonl": "64fbde77b7dce6c6feea3d45b44a6d64bdaa3e7f41c294fa374ce948eea5296d",
    "data/symptoms.jsonl": "c487f8cc387e60a356450aaac61b5d645ae123f8a0fc39d98be9a628aabe3899",
    "data/symptom_names.jsonl": "1b03981ea560f943d90dc3f7cde11acd64ac4b2a47a9438af2dff0d95a8e8889",
    "evaluate.py": "64c6745fb4d9453ece7db4356c10a6c313c53c8047244366bb08c457b5bdc025",
}

# sha256 of the simulator files shipped in this kit (checked by `viosce check`).
SIMULATOR_FILES = {
    "patient/engine.py": "470b9c09e42b88d5d0db4ee7122e3d127f2c0288e84a36be0bb0c3ff2b7955d0",
    "patient/data/sim_r10L-2.json": "ef43bbc57f4c0f0036354e71004bee3f4681869983a5c5d524a811334f420b45",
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
