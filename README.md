# ViOSCE — Vietnamese Outpatient Simulated Clinical Encounters

[![tests](https://github.com/nghiaump/ViOSCE/actions/workflows/tests.yml/badge.svg)](https://github.com/nghiaump/ViOSCE/actions/workflows/tests.yml) ![code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-52514e) ![data: CC BY 4.0](https://img.shields.io/badge/data-CC_BY_4.0-52514e) [![dataset: Hugging Face](https://img.shields.io/badge/dataset-Hugging_Face-2a78d6)](https://huggingface.co/datasets/nghiaump/ViOSCE) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24672205.svg)](https://doi.org/10.5281/zenodo.24672205)

ViOSCE is a benchmark for interactive history-taking and diagnosis in Vietnamese. A doctor agent receives only the patient's opening statement,
interviews a simulated adult patient (at most 50 questions, one question per turn) and then submits a ranked list of at most 30 diseases from a fixed
catalog of 2,033 diseases. The primary metric is strict MRR@30; Recall@10 is reported next to it. The patients are simulated from written
standardized-patient profiles; they are not real patient records. The disease and symptom catalogs and the question bank were validated by qualified physicians. The simulated patient profiles are being sent for physician review.

<p align="center"><img src="https://huggingface.co/datasets/nghiaump/ViOSCE-assets/resolve/main/1.3.3/fig1_overview.png" alt="ViOSCE at a glance: the task shown with the opening of a real dev interview, what the release contains, and strict MRR@30 of every agent on test_seen" width="880"></p>
<p align="center"><sub><b>Figure 1.</b> The task, shown with a real <code>dev</code> interview (English gloss in grey); what the release contains; strict MRR@30 on the held-out <code>test_seen</code> patients, 95% CI († asks from the ViOSCE question bank).</sub></p>

This repository holds the code and the published results. The data is on the Hugging Face Hub.

| path | content |
|---|---|
| [`kit/`](kit/) | the `viosce` Python package: standalone patient simulator, interview environment, sample doctor agents, official scoring, submission checks ([`kit/README.md`](kit/README.md)) |
| [`evaluate.py`](evaluate.py) | the official scorer (standard library only; identical to the dataset's `evaluate.py` and to `kit/src/viosce/_evaluate.py`) |
| [`leaderboard/`](leaderboard/) | `leaderboard.json` (every published number) and `dev_per_case.jsonl` (per-case `dev` scores of every leaderboard agent, for paired comparisons) |
| [`CHANGELOG.md`](CHANGELOG.md) | release notes, shared with the dataset |

**Data:** [huggingface.co/datasets/nghiaump/ViOSCE](https://huggingface.co/datasets/nghiaump/ViOSCE) — catalog, question bank, 1,152 public `dev` profiles and the 100-profile ViOSCE-Lite subset
(gated: access is approved automatically after you accept the access conditions). The held-out `test_seen` (362) and `test_unseen` (198) profiles are
not released; they are run by the maintainers.

## Quickstart
```bash
git clone https://github.com/nghiaump/ViOSCE.git && cd ViOSCE
python -m venv .venv && . .venv/bin/activate
pip install "./kit[hub]"                 # Python >= 3.10
hf auth login                            # after accepting the access conditions on the dataset page; the kit then downloads the data itself

# smoke test: no GPU, scripted offline patient, random doctor (the run is labelled custom; it reads the gated dev profiles)
viosce run --doctor random --patient-offline scripted --out runs/smoke --limit 2 && viosce score runs/smoke
```
Official runs need the official patient simulator (Gemma 4 26B-A4B-it, AWQ 4-bit, `cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit`, on vLLM; one 24 GB GPU is enough) — see
[`kit/README.md`](kit/README.md) §2. No GPU? Get a free patient API key on the [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) and replace the two
`--patient-*` options below with `--patient-hosted` (§2a). Then:
```bash
viosce check --patient-base-url http://127.0.0.1:8000/v1 --patient-model viosce-patient
viosce run --doctor llm --doctor-base-url <your endpoint> --doctor-model <your model> \
  --patient-base-url http://127.0.0.1:8000/v1 --patient-model viosce-patient --subset lite --out runs/my-llm
viosce score runs/my-llm
viosce compare runs/my-llm               # paired difference to every leaderboard agent on the same dev profiles, 95% CI over diseases
```
`evaluate.py` can also be run directly on a predictions file: `python evaluate.py --predictions predictions.jsonl --data <dataset snapshot>`.

## ViOSCE Playground: play the doctor, or run without a GPU
**Play in the browser.** On the [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) Space (Hugging Face account with access to the dataset), pick a `dev` patient, take the
history in Vietnamese (up to 50 questions), submit up to 30 ranked diagnoses and compare your rank with the leaderboard agents on the same patient; then see
GRACE's top 10, interview and accumulated record on that patient.

**No GPU needed for agents.** The maintainers host the official patient model. Sign in on the Space, create a free patient API key, and run with
`--patient-hosted`; such runs are official:
```bash
export VIOSCE_PATIENT_API_KEY=vsk_...
viosce check --patient-hosted
viosce run --doctor llm --doctor-base-url <your endpoint> --doctor-model <your model> --patient-hosted --subset lite --out runs/my-llm
```
Only the patient's model calls leave your machine; your doctor runs wherever you choose. Each key has a daily budget (ViOSCE-Lite fits in one day), the
endpoint accepts only the kit's patient prompts, and request contents are not stored: see the
[Playground section of the dataset card](https://huggingface.co/datasets/nghiaump/ViOSCE#viosce-playground-play-the-doctor-or-run-without-a-gpu).

## Leaderboard
*maintainers' runs on the resources released as 0.12 (before the physician validation); the validation changed no disease or symptom id, so the credit sets and these scores are unchanged, and the question-bank changes listed in the changelog (1.0.0) take effect in new runs.*

<p align="center"><img src="https://huggingface.co/datasets/nghiaump/ViOSCE-assets/resolve/main/1.3.3/fig2_results.png" alt="Strict MRR@30 with 95% confidence intervals for every agent on test_seen and test_unseen, and strict recall at k from 1 to 10 on test_seen" width="880"></p>

| agent | `test_seen` strict MRR@30 [95% CI] | `test_seen` R@10 (%) | `test_unseen` strict MRR@30 [95% CI] | `test_unseen` R@10 (%) | `test_seen` macro-system MRR@30 | `test_seen` lenient MRR@30 | `dev` strict MRR@30 (development) | ViOSCE-Lite strict MRR@30 | mean questions | patient fallback (% of turns) |
|---|---|---|---|---|---|---|---|---|---|---|
| GRACE | **0.460** [0.420, 0.499] | 79.0 | **0.428** [0.363, 0.495] | 78.5 | 0.477 | 0.509 | 0.449 | 0.425 | 50.0 | 2.5 |
| Kit sample doctor | **0.271** [0.231, 0.312] | 42.0 | **0.261** [0.192, 0.336] | 35.9 | 0.271 | 0.345 | 0.284 | 0.291 | 46.0 | 6.1 |
| MediQ-style | **0.240** [0.202, 0.278] | 38.1 | **0.218** [0.150, 0.292] | 31.3 | 0.245 | 0.302 | 0.176 (n = 300) | — | 40.6 | 7.0 |
| Strengthened free doctor | **0.221** [0.184, 0.258] | 36.5 | **0.229** [0.161, 0.300] | 32.3 | 0.229 | 0.294 | 0.232 | 0.195 | 49.2 | 7.6 |
| Bank doctor (LLM + question bank) | **0.218** [0.182, 0.255] | 35.4 | **0.199** [0.135, 0.269] | 31.8 | 0.227 | 0.301 | 0.200 | 0.201 | 41.7 | 2.9 |
| AgentClinic-style | **0.179** [0.145, 0.214] | 28.4 | **0.217** [0.145, 0.295] | 28.8 | 0.193 | 0.253 | 0.214 | 0.206 | 41.8 | 12.0 |
| No questions (floor) | **0.106** [0.079, 0.134] | 19.9 | **0.059** [0.029, 0.097] | 12.1 | 0.112 | 0.134 | 0.089 | 0.053 | 0.0 | — |

`test_seen` n = 362; `test_unseen` n = 198; `dev` n = 1152. Ranked by `test_seen` strict MRR@30 (primary). 95% CI: bootstrap over diseases. Run: bench-l4, the maintainers' leaderboard run (first of its two pre-registered test openings: GRACE against the baseline agents), scorer version d505b84563afb174; simulator Gemma 4 26B-A4B-it, AWQ 4-bit, simulator r10L-2. All agents were run on the same profiles with the same simulator, budget (50 questions) and LLM. MediQ-style was run on a pre-registered hash-stratified subset of `dev` (its `dev` cell is the mean over that subset); every other agent covers every profile, and a profile without a final list scores 0. Mean questions and patient fallback are over all interviews of the run (fallback for the kit sample doctor: test splits). `dev` and ViOSCE-Lite are development numbers; the leaderboard is the test columns.

**Checks on GRACE's lead.** GRACE is the author's own method and asks from the ViOSCE question bank, which the profiles were written against. Its lead was therefore checked four ways (strict MRR@30; on the held-out splits, aggregate numbers only):
- *The bank without GRACE's reasoning.* The Bank doctor asks from the same bank with the same LLM. It scored within or below the range of the four free-form agents (0.218 against 0.179–0.271 on `test_seen`, 0.199 against 0.217–0.261 on `test_unseen`), so asking from the bank did not by itself raise the score; GRACE leads it by +0.24 and +0.23.
- *The simulator's fallback path.* Restricted to cases where a baseline's fallback rate was at most GRACE's on the same case, GRACE's lead remained +0.21 to +0.32 (`test_seen`) and +0.15 to +0.26 (`test_unseen`), every 95% CI above 0 (lowest lower bound 0.008); fallback rate is not correlated with per-case reciprocal rank (|Spearman ρ| ≤ 0.07).
- *Diagnoses in the agents' own words.* The free-form baselines and the Bank doctor end by choosing 30 catalog entries, the Kit sample doctor by matching at most 10 names. In a pre-registered replay of the locked interviews of these five baselines, each wrote up to 30 diagnoses in its own words, mapped to catalog entries afterwards; GRACE's lead was then +0.109 to +0.142 (`test_seen`) and +0.104 to +0.142 (`test_unseen`), every 95% CI above 0, with any case for which a baseline returned no list counted as correct at rank 1.
- *Re-running GRACE.* From the gated [GRACE reference](https://huggingface.co/nghiaump/GRACE-reference) files, GRACE's learned encoders rebuilt on a CPU return the same 30 candidates on all 1,150 `dev` records with a ranked list, and the public scorer gives GRACE 0.449 strict MRR@30 on `dev`, within 0.0001 of the leaderboard value. The [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) shows GRACE's interview and accumulated record on the `dev` patients.

GRACE was not tuned on ViOSCE: its configuration was fixed on the author's own development data, and the agents, configurations and analysis were registered before the test splits were opened. Independent checks: GRACE's `dev` row can be checked from the GRACE reference files (the runner for GRACE's live interviews is not yet released); the kit, scorer, `dev` profiles and per-case `dev` results (`leaderboard/dev_per_case.jsonl`) are public; the official patient is hosted (no GPU needed, see the [Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground)), so anyone can run the Kit sample doctor, the floor or their own agent on the same patients; and the held-out splits are run for any team on request (see *Submitting results* below). Re-runs by others are welcome in [Discussions](https://github.com/nghiaump/ViOSCE/discussions).

Measurement conditions: the simulator answers free-form questions less reliably than questions phrased like the question bank. Agent descriptions, the
patient fallback rates and the known simulator limitations are in the [dataset card](https://huggingface.co/datasets/nghiaump/ViOSCE#leaderboard).

## Submitting results
* **`dev` and ViOSCE-Lite** (development results): run with the official patient, then
  ```bash
  viosce submit prepare runs/my-llm --out submission/ --agent-name "My agent" --agent-model my-llm
  viosce submit validate submission/
  ```
  and open a pull request that adds the `submission/` folder as `submissions/<agent-name>/`. The maintainers re-run `viosce submit validate` and add the
  row to `leaderboard/` as a development result.
* **Held-out test splits:** open a thread in [Discussions](https://github.com/nghiaump/ViOSCE/discussions) with either a container image or repository that runs the agent against an
  OpenAI-compatible patient endpoint, or an OpenAI-compatible endpoint for your agent. The maintainers run the patient simulator on their own hardware;
  only aggregate scores are returned, at most 3 runs per team per month, and every submitted run is listed.

## Citation
```bibtex
@misc{viosce2026,
  title  = {ViOSCE: Vietnamese Outpatient Simulated Clinical Encounters, a Benchmark for Interactive History-Taking and Diagnosis},
  author = {Nguyen, Dai-Nghia},
  year   = {2026},
  note   = {Version 1.3.3},
  doi    = {10.5281/zenodo.24672205},
  url    = {https://huggingface.co/datasets/nghiaump/ViOSCE}
}
```
GitHub's "Cite this repository" button reads [`CITATION.cff`](CITATION.cff).

## License
Copyright (c) 2026 Dai-Nghia Nguyen. Code (`kit/`, `evaluate.py`): Apache-2.0 ([`LICENSE`](LICENSE), [`NOTICE`](NOTICE)). Results files (`leaderboard/`) and the simulator resources in
`kit/src/viosce/patient/data/`: CC BY 4.0 with a WHO ICD-11 exception, as the dataset ([`DATA_LICENSE.md`](DATA_LICENSE.md)).

## Authors and contact
Dai-Nghia Nguyen — University of Science, Vietnam National University Ho Chi Minh City (VNU-HCM). ORCID [0009-0001-8575-5634](https://orcid.org/0009-0001-8575-5634) · Scopus Author ID [58778453100](https://www.scopus.com/authid/detail.uri?authorId=58778453100).

**Authorship.** ViOSCE is an original work by Dai-Nghia Nguyen, who conceived and created it and holds its copyright. The author's work covers ViOSCE as a whole, including the selection, coordination and arrangement of its content, and each of its parts: the disease and symptom catalogs, the question bank, the patient-profile schema and the simulated patient profiles, the writing rubrics and acceptance criteria, the case mix and data splits, the interview protocol and the patient-simulator resources, the scoring rules, the evaluation kit and the documentation. The author designed each part, verified the catalogs, supplied the source material, defined the review procedure, reviewed samples and validated the results against the acceptance criteria. Language models were used as tools under the author's direction, to write profile text to the author's specification and to check it against the author's criteria. They are not authors or contributors of ViOSCE, and they did not decide what ViOSCE contains. The author takes full responsibility for its content. ViOSCE is the author's personal work, created on the author's own initiative; the affiliation identifies the author.

**Contributions** ([CRediT](https://credit.niso.org/), ANSI/NISO Z39.104-2022). Dai-Nghia Nguyen: Conceptualization, Methodology, Data curation, Investigation, Formal analysis, Software, Validation, Visualization, Resources, Project administration, Writing – original draft, Writing – review & editing.

**What the copyright covers.** The author's original expression, and the selection, coordination and arrangement of the content. It does not extend to facts or medical knowledge as such, to third-party material (the WHO ICD-11 fields, see License), or to the methods of other works that are re-implemented here as cited baselines. The patient profiles are simulated; they are not records of real patients.

**Attribution and moral rights.** Credit line for reuse: *ViOSCE by Dai-Nghia Nguyen, https://doi.org/10.5281/zenodo.24672205, licensed under CC BY 4.0* (data) or Apache-2.0 (code); state any changes you made. The author asserts the moral right to be identified as the author of ViOSCE.

**Evidence of authorship.** Each release has an authorship manifest (the SHA-256 of every file, including the held-out splits) timestamped with RFC 3161 and OpenTimestamps; the code, scorer and leaderboard of each release are archived with a DOI on Zenodo and in Software Heritage (the patient profiles are not in these archives).

Questions and error reports: [Discussions](https://github.com/nghiaump/ViOSCE/discussions) or
[issues](https://github.com/nghiaump/ViOSCE/issues).
