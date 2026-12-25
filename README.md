# ViOSCE — Vietnamese Outpatient Simulated Clinical Encounters

[![tests](https://github.com/nghiaump/ViOSCE/actions/workflows/tests.yml/badge.svg)](https://github.com/nghiaump/ViOSCE/actions/workflows/tests.yml) ![code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-52514e) ![data: CC BY 4.0](https://img.shields.io/badge/data-CC_BY_4.0-52514e) [![dataset: Hugging Face](https://img.shields.io/badge/dataset-Hugging_Face-2a78d6)](https://huggingface.co/datasets/nghiaump/ViOSCE) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24672205.svg)](https://doi.org/10.5281/zenodo.24672205)

ViOSCE is a benchmark for interactive history-taking and diagnosis in Vietnamese. A doctor agent receives only the patient's opening statement,
interviews a simulated adult patient (at most 50 questions, one question per turn) and then submits a ranked list of at most 30 diseases from a fixed
catalog of 2,033 diseases. The primary metric is strict MRR@30; Recall@10 is reported next to it. The patients are simulated from written
standardized-patient profiles; they are not real patient records. The disease and symptom catalogs and the question bank were validated by qualified physicians. The simulated patient profiles are being sent for physician review.

<p align="center"><img src="https://huggingface.co/datasets/nghiaump/ViOSCE-assets/resolve/main/2.0.2/fig1_overview.png" alt="ViOSCE at a glance: the task shown with the opening of a real dev interview, what the release contains, and strict MRR@30 of every agent on test_seen" width="880"></p>
<p align="center"><sub><b>Figure 1.</b> The task, shown with a real <code>dev</code> interview (English gloss in grey); what the release contains; strict MRR@30 on the held-out <code>test_seen</code> patients, 95% CI († asks from the ViOSCE question bank).</sub></p>

This repository holds the code and the published results. The data is on the Hugging Face Hub.

| path | content |
|---|---|
| [`kit/`](kit/) | the `viosce` Python package: standalone patient simulator, interview environment, sample doctor agents, official scoring, submission checks ([`kit/README.md`](kit/README.md)) |
| [`evaluate.py`](evaluate.py) | the official scorer (standard library only; identical to the dataset's `evaluate.py` and to `kit/src/viosce/_evaluate.py`) |
| [`leaderboard/`](leaderboard/) | `leaderboard.json` (every published number) and `dev_per_case.jsonl` (per-case `dev` scores of the published agents, for paired comparisons; the field `simulator_version` names the patient) |
| [`CHANGELOG.md`](CHANGELOG.md) | release notes, shared with the dataset |

**Data:** [huggingface.co/datasets/nghiaump/ViOSCE](https://huggingface.co/datasets/nghiaump/ViOSCE) — catalog, question bank, 1,435 public `dev` profiles and the 100-profile ViOSCE-Lite subset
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
viosce compare runs/my-llm               # paired difference to the published agents run with the same patient, 95% CI over diseases
```
`evaluate.py` can also be run directly on a predictions file: `python evaluate.py --predictions predictions.jsonl --data <dataset snapshot>`.

## The simulated patient
From 2.0.0 the default patient is **cert-2**: code builds every answer from sentences stored in the profile, and the language model only chooses, from closed lists, which stored sentence answers the question. It can pick a wrong
sentence, but it cannot make up a symptom, a number or a medicine. Every run records these choices, and `viosce replay <run>` rebuilds the interviews from the record without a GPU. Measured error rates and known limits are in the
[dataset card](https://huggingface.co/datasets/nghiaump/ViOSCE#patient-stability). Scores obtained with cert-2 and with r10L-2 (the patient of 1.x, `--simulator r10L-2`) are not comparable.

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
endpoint accepts only the kit's patient prompts, an identical request gets the same answer, and your doctor's questions are not stored: see the
[Playground section of the dataset card](https://huggingface.co/datasets/nghiaump/ViOSCE#viosce-playground-play-the-doctor-or-run-without-a-gpu).

## Reference results with simulator cert-2
Doctors shipped in the kit, run by the maintainers with the default patient of 2.0.0. They are reference points for your own runs, not a ranking of methods. All of them use the patient's language model as the doctor,
a budget of 50 questions and temperature 0. 95 % CI: bootstrap over diseases (10,000 resamples).

| doctor | `test_seen` (362) strict MRR@30 | `test_unseen` (198) strict MRR@30 | `test_seen` R@10 (%) | `dev` (1,435) strict MRR@30 | ViOSCE-Lite strict MRR@30 | questions (mean) |
|---|---|---|---:|---|---|---:|
| Kit sample doctor (own questions) | 0.307 [0.266, 0.350] | 0.270 [0.203, 0.344] | 46.7 | 0.313 [0.276, 0.351] | 0.256 [0.183, 0.334] | 45.7 |
| Bank doctor (questions from the bank) | 0.276 [0.236, 0.317] | 0.263 [0.193, 0.339] | 41.4 | 0.290 [0.254, 0.327] | 0.290 [0.211, 0.371] | 38.8 |
| No questions (floor) | 0.104 [0.079, 0.132] | 0.065 [0.032, 0.107] | 20.2 | 0.090 [0.071, 0.110] | 0.056 [0.026, 0.092] | 0.0 |

**Effect of the corrections to the held-out profiles.** The self-consistency corrections of 2.0.0 also cover the held-out splits. The Kit sample doctor was therefore run on both versions of the 560 held-out profiles, with the same
patient. Corrected minus uncorrected, strict MRR@30: +0.014 [-0.008, +0.037] over all profiles, and -0.024 [-0.092, +0.036] over the 53 profiles where the patient's words changed. Both intervals include zero.
The uncorrected version is kept by the maintainers, so 1.x results can still be reproduced.

## Leaderboard
> These rows were run on release 1.4.0 with simulator r10L-2, the default of releases 1.x. They are not comparable with runs that use cert-2.

*official — the maintainers' run of all seven agents in one batch on release 1.4.0, the validation freeze (disease and symptom catalogs and question bank validated by physicians); it replaces the preview numbers, which are kept in the changelog (1.5.0).*

<p align="center"><img src="https://huggingface.co/datasets/nghiaump/ViOSCE-assets/resolve/main/2.0.2/fig2_results.png" alt="Strict MRR@30 with 95% confidence intervals for every agent on test_seen and test_unseen, and strict recall at k from 1 to 10 on test_seen" width="880"></p>

| agent | `test_seen` strict MRR@30 [95% CI] | `test_seen` R@10 (%) | `test_unseen` strict MRR@30 [95% CI] | `test_unseen` R@10 (%) | all test (560) strict MRR@30 | `test_seen` macro-system MRR@30 | `test_seen` lenient MRR@30 | `test_unseen` lenient MRR@30 | mean questions | patient fallback (% of turns) |
|---|---|---|---|---|---|---|---|---|---|---|
| GRACE | **0.468** [0.428, 0.508] | 79.8 | **0.453** [0.384, 0.525] | 78.3 | 0.463 | 0.484 | 0.517 | 0.477 | 50.0 | 2.5 |
| Kit sample doctor | **0.277** [0.236, 0.320] | 39.5 | **0.278** [0.206, 0.353] | 39.4 | 0.277 | 0.284 | 0.367 | 0.320 | 46.6 | 6.2 |
| MediQ-style | **0.230** [0.193, 0.268] | 36.7 | **0.212** [0.150, 0.278] | 33.8 | 0.224 | 0.243 | 0.302 | 0.258 | 49.9 | 6.7 |
| AgentClinic-style | **0.221** [0.183, 0.260] | 32.9 | **0.216** [0.148, 0.287] | 31.3 | 0.219 | 0.222 | 0.306 | 0.260 | 42.5 | 12.4 |
| Strengthened free doctor | **0.216** [0.179, 0.254] | 33.7 | **0.222** [0.152, 0.297] | 31.8 | 0.218 | 0.225 | 0.296 | 0.284 | 49.1 | 7.5 |
| Bank doctor (LLM + question bank) | **0.194** [0.160, 0.230] | 31.5 | **0.213** [0.151, 0.281] | 34.3 | 0.201 | 0.202 | 0.271 | 0.259 | 46.1 | 2.7 |
| No questions (floor) | **0.101** [0.075, 0.128] | 19.3 | **0.066** [0.032, 0.107] | 14.6 | 0.088 | 0.107 | 0.127 | 0.087 | 0.0 | — |

`test_seen` n = 362; `test_unseen` n = 198; all test n = 560. Ranked by `test_seen` strict MRR@30 (primary); the order is the same on all test profiles. 95% CI: bootstrap over diseases. Run: bench-l4r, the maintainers' re-run of the seven leaderboard agents on release 1.4.0 (agents, configurations and analysis registered before the run; test splits scored once), scorer version d505b84563afb174; simulator Gemma 4 26B-A4B-it, AWQ 4-bit, simulator r10L-2. All agents were run in one batch on the same profiles with the same simulator, budget (50 questions) and LLM. Intention-to-treat: every profile counts, and a profile without a final list scores 0 (profiles without a final list, of 560: Kit sample doctor 1, MediQ-style 1). Mean questions and patient fallback are over all test interviews of the run.

| GRACE minus … | `test_seen` [95% CI] | `test_unseen` [95% CI] | all test [95% CI] |
|---|---|---|---|
| Kit sample doctor | +0.191 [0.151, 0.230] | +0.175 [0.103, 0.246] | +0.185 [0.149, 0.220] |
| MediQ-style | +0.238 [0.195, 0.280] | +0.241 [0.173, 0.311] | +0.239 [0.203, 0.276] |
| AgentClinic-style | +0.247 [0.202, 0.293] | +0.237 [0.167, 0.310] | +0.243 [0.206, 0.282] |
| Strengthened free doctor | +0.252 [0.208, 0.295] | +0.231 [0.156, 0.304] | +0.244 [0.206, 0.283] |
| Bank doctor (LLM + question bank) | +0.274 [0.229, 0.319] | +0.240 [0.164, 0.313] | +0.262 [0.223, 0.300] |
| No questions (floor) — outside the Holm family | +0.367 [0.325, 0.409] | +0.387 [0.318, 0.458] | +0.374 [0.339, 0.411] |

Strict MRR@30, paired by profile; 95% CI by bootstrap over gold diseases (10,000 resamples). GRACE is higher than each of the five baselines on every block after Holm correction over the five baselines (adjusted p < 1e-4 in every comparison; the bootstrap resolves p down to 1e-4).

**Development reference**, not part of the leaderboard: `dev` and ViOSCE-Lite numbers from the bench-l4 preview run on the resources released as 0.12, before the physician validation.

| agent | `dev` strict MRR@30 (n = 1,152) | ViOSCE-Lite strict MRR@30 |
|---|---|---|
| GRACE | 0.449 | 0.425 |
| Kit sample doctor | 0.284 | 0.291 |
| MediQ-style | 0.289 / 0.254 (n = 300) | — |
| AgentClinic-style | 0.214 | 0.206 |
| Strengthened free doctor | 0.232 | 0.195 |
| Bank doctor (LLM + question bank) | 0.200 | 0.201 |
| No questions (floor) | 0.089 | 0.053 |

MediQ-style was run on a pre-registered hash-stratified subset of `dev`; every other agent covers all 1,152 `dev` profiles of that release. The MediQ-style cell gives two later runs of the same code on the same 300 profiles; they replace the value printed up to 2.0.1 (0.176), because in that run 172 of the 300 interviews ended early on failed model calls. The test numbers are not affected (failed calls ended 3 of 560 interviews). In `leaderboard/dev_per_case.jsonl` (per-profile `dev` scores, used by `viosce compare`), the rows with `simulator_version` r10L-2 come from this run (MediQ-style: from the first of its two later runs); the cert-2 rows are the reference runs above.

**Checks on GRACE's lead.** GRACE is the author's own method and asks from the ViOSCE question bank, which the profiles were written against. Its lead was therefore checked four ways (strict MRR@30; on the held-out splits, aggregate numbers only):
- *The bank without GRACE's reasoning.* The Bank doctor asks from the same bank with the same LLM. It scored within or below the range of the four other question-asking baselines (0.194 against 0.216–0.277 on `test_seen`, 0.213 against 0.212–0.278 on `test_unseen`), so asking from the bank did not by itself raise the score; GRACE leads it by +0.27 and +0.24.
- *The simulator's fallback path.* In the preview run (resources released as 0.12, pre-registered analysis), restricted to cases where a baseline's fallback rate was at most GRACE's on the same case, GRACE's lead remained +0.21 to +0.32 (`test_seen`) and +0.15 to +0.26 (`test_unseen`), every 95% CI above 0 (lowest lower bound 0.008); fallback rate is not correlated with per-case reciprocal rank (|Spearman ρ| ≤ 0.07).
- *Diagnoses in the agents' own words.* The free-form baselines and the Bank doctor end by choosing 30 catalog entries, the Kit sample doctor by matching at most 10 names. In a pre-registered replay of the locked preview-run interviews of these five baselines, each wrote up to 30 diagnoses in its own words, mapped to catalog entries afterwards; GRACE's lead was then +0.109 to +0.142 (`test_seen`) and +0.104 to +0.142 (`test_unseen`), every 95% CI above 0, with any case for which a baseline returned no list counted as correct at rank 1.
- *Re-running GRACE.* From the gated [GRACE reference](https://huggingface.co/nghiaump/GRACE-reference) files, GRACE's learned encoders rebuilt on a CPU return the same 30 candidates on all 1,150 `dev` records with a ranked list, and the public scorer gives GRACE 0.449 strict MRR@30 on `dev`, within 0.0001 of its `dev` reference value. The [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) shows GRACE's interview and accumulated record on the `dev` patients.

GRACE was not tuned on ViOSCE: its configuration was fixed on the author's own development data, and the agents, configurations and analysis were registered before the test splits were opened. Independent checks: GRACE's `dev` row can be checked from the GRACE reference files (the runner for GRACE's live interviews is not yet released); the kit, scorer, `dev` profiles and per-case `dev` results (`leaderboard/dev_per_case.jsonl`) are public; the official patient is hosted (no GPU needed, see the [Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground)), so anyone can run the Kit sample doctor, the floor or their own agent on the same patients; and the held-out splits are run for any team on request (see *Submitting results* below). Re-runs by others are welcome in [Discussions](https://github.com/nghiaump/ViOSCE/discussions).

Measurement conditions of this leaderboard: simulator r10L-2 answers free-form questions less reliably than questions phrased like the question bank. Agent descriptions, the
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
  note   = {Version 2.0.2},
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
