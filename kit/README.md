# viosce — evaluation kit for ViOSCE

ViOSCE (*Vietnamese Outpatient Simulated Clinical Encounters*) is an interactive history-taking benchmark: an agent interviews a simulated
Vietnamese patient (at most 50 questions) and then submits a ranked list of at most 30 catalog diseases. This kit lets you **play** the `dev` split
with your own LLM as the doctor:

* a **standalone patient simulator** (version `cert-2`) that calls any OpenAI-compatible server — no database, no internal code;
* an **interview environment** (`reset` / `step`, Gymnasium-style) that enforces the protocol;
* **sample agents**: a free-form LLM doctor, a question-bank LLM doctor (`--doctor bank`: it may only ask questions of the bank, word for word), a random
  doctor and a "no-question" floor;
* the **official scorer** (the dataset's `evaluate.py`), run directories that resume, and submission checks.

Code: Apache-2.0 (`LICENSE`). Data: CC BY 4.0 with an ICD-11 exception (`DATA_LICENSE.md`, dataset card).

| version | value |
|---|---|
| kit | 2.0.2 |
| patient simulator | cert-2 (`--simulator r10L-2` reproduces the 1.x condition; such a run is *custom*) |
| dataset | 2.0.2 (sha256 of the files the kit reads are pinned in `src/viosce/version.py`) |
| patient guard | v3, experimental, off by default (§10) |

## 1. Install
The data is gated: accept the access conditions on the dataset page first, then download it with the `hf` command of `huggingface_hub`
(the older `huggingface-cli` no longer works in current versions):
```bash
python -m venv .venv && . .venv/bin/activate
pip install -U huggingface_hub
hf auth login                     # the account that accepted the access conditions
hf download nghiaump/ViOSCE --repo-type dataset --local-dir ViOSCE
pip install ./ViOSCE/kit          # Python ≥ 3.10; only dependency: openai
```
The kit looks for the data in `--data <dir>`, then `$VIOSCE_DATA`, then the current directory and `./ViOSCE` (kit ≥ 1.1.0); otherwise it downloads
it with `huggingface_hub` (`pip install "./ViOSCE/kit[hub]"`). Run the commands below from the directory that contains `ViOSCE/`, or set
`VIOSCE_DATA`.

## 2. Serve the official patient
The patient model is part of the score. The official patient is **Gemma 4 26B-A4B-it, AWQ 4-bit** (`cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit`, revision
`5c5db8a7`) on **vLLM 0.19.1**, temperature 0, with constrained decoding (`structured_outputs.choice`) for the simulator's closed choices. One 24 GB GPU
is enough:
```bash
vllm serve cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit --revision 5c5db8a7 --served-model-name viosce-patient \
  --max-model-len 8192 --language-model-only --gpu-memory-utilization 0.90 --port 8000
viosce check --patient-base-url http://127.0.0.1:8000/v1 --patient-model viosce-patient
```
`viosce check` verifies the dataset and simulator files (sha256), asks the endpoint which weights it serves and whether it honours constrained choices.
Any other patient model, server or decoding still runs, but the run is labelled **custom** and is not comparable to the leaderboard.

**How "official" is decided.** `viosce check` and `run.json` compare the `root` that the server reports for `--patient-model` with
`cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit`, and check that closed choices are constrained. vLLM reports what it loaded: serve by repository id
(weights already in the Hugging Face cache also work offline with `HF_HUB_OFFLINE=1`); serving from a local directory path makes the run "custom".
The revision and the vLLM version are not verified by the kit: state them when you report results.

### 2a. No GPU: use the hosted official patient
The maintainers host the official patient for users without a 24 GB GPU (best effort, on the author's own hardware; it can pause). Sign in on the
[ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) Space with the Hugging Face account that has access to the dataset,
create a patient API key, and pass `--patient-hosted` (= `--patient-base-url https://viosce-api.pentium.ink/v1 --patient-model viosce-patient`):
```bash
export VIOSCE_PATIENT_API_KEY=vsk_...
viosce check --patient-hosted                      # should report "official": true
viosce run --doctor llm --subset lite --patient-hosted \
  --doctor-base-url https://your-llm.example/v1 --doctor-model your-model --doctor-api-key "$YOUR_LLM_KEY" \
  --out runs/my-agent --concurrency 4
```
Runs that use it are official. Each key has a few concurrent calls and a daily token budget (shown on the Space); the endpoint accepts only the
simulator's requests. An identical request (temperature 0) gets the same answer: the endpoint keeps each patient answer under a one-way hash of the
request. Your doctor's questions, the prompts and IP addresses are not stored.
The same Space also has a play mode (ViOSCE ≥ 1.2.0): interview a `dev` patient yourself in the browser, submit up to 30 diagnoses and compare your rank
with the leaderboard agents on that case. Nothing to install.

### 2b. One GPU is enough (both roles on a single 24 GB card)
The patient and the doctor can share **one** vLLM server and one consumer GPU. Serve the official patient once (command above, add `--max-num-seqs 24`) and point
both roles at it:
```bash
viosce run --doctor llm \
  --doctor-base-url http://127.0.0.1:8000/v1 --doctor-model viosce-patient \
  --patient-base-url http://127.0.0.1:8000/v1 --patient-model viosce-patient \
  --out runs/one-gpu --concurrency 24
```
With simulator cert-2 the sample doctor used about 60,000 prompt tokens per case and the patient about 85,000 (45.4 questions per case).
The 1,435 `dev` cases took 4.4 hours on two RTX 3090 cards (vLLM 0.19.1, 16 cases in parallel; the server also handled other jobs for part of that time). Start with `--limit 20` to check your setup in a few minutes.

Other setups:
* **Your own LLM as the doctor, through an API** (OpenAI-compatible: a hosted model, OpenRouter, Ollama on another machine …): keep only the patient on your GPU, or
  use the hosted patient (§2a), and pass the API's `--doctor-base-url` / `--doctor-model` / `--doctor-api-key`. This is still an official run — the score depends
  on the patient being the official one. Cost: the sample doctor sends about 60,000 prompt tokens per case, so about
  6 million for ViOSCE-Lite and 86 million for the full `dev` split. For APIs that reject some parameters: `--doctor-no-seed` (send no `seed`),
  `--doctor-token-param max_completion_tokens` (e.g. OpenAI reasoning models), `--doctor-ask-tokens` / `--doctor-decide-tokens` (256 / 512 by default;
  raise them for thinking models, or turn thinking off with `--doctor-extra-body`). A 400 error is not retried and the case is logged as an error.
* **A second local model on the same card is not recommended:** the official patient's weights take about 17 GB, leaving room only for a very small doctor
  (≈ 2B) with little cache. To test your own small model, run it on another device or on the CPU (Ollama / llama.cpp expose an OpenAI-compatible endpoint; slower,
  since each case sends about 60,000 prompt tokens to the doctor), or use the patient's server as the doctor.
* **GPUs with less than 24 GB, or no GPU:** the official patient does not fit; use the hosted patient (§2a). Any other patient model / server (e.g. a smaller
  quantisation) still runs, but the run is labelled *custom* and is not comparable to the leaderboard.

## 3. Run the sample doctor
Any OpenAI-compatible endpoint can be the doctor (vLLM, Ollama, a hosted API, or the same server as the patient):
```bash
viosce run --doctor llm \
  --doctor-base-url http://127.0.0.1:8001/v1 --doctor-model my-medical-llm \
  --patient-base-url http://127.0.0.1:8000/v1 --patient-model viosce-patient \
  --out runs/my-medical-llm --limit 20 --concurrency 8
viosce score runs/my-medical-llm
```
Useful flags: `--dry-run` (print the plan and config hash, no calls) · `--limit N` · `--order sha256:<salt>` (fixed pseudo-random subset) ·
`--ids-file` · `--concurrency` · `--seed` · `--doctor-extra-body '{"chat_template_kwargs": {"enable_thinking": false}}'` (passed to every doctor request) ·
`--guard v3` (patient-side anti-cheat layer, experimental, §10).
API keys: doctor `--doctor-api-key` or `$VIOSCE_DOCTOR_API_KEY` / `$OPENAI_API_KEY`; patient `--patient-api-key` or `$VIOSCE_PATIENT_API_KEY` only (since kit
1.1.0 the patient never falls back to `$OPENAI_API_KEY`, so a doctor's API key is not sent to a patient endpoint).

**Compare with a published agent**: `viosce compare runs/my-llm` scores your `dev` run on the profiles it shares with the published per-case scores
(`leaderboard/dev_per_case.jsonl`; the field `simulator_version` names the patient, and only rows with the same patient as your run are used) and prints your difference to each agent with a 95% CI from a
paired bootstrap over diseases (`--metric strict_rr30 | lenient_rr30 | strict_hit10`, `--json`). Works for full `dev` and Lite runs.

**ViOSCE-Lite** (dataset ≥ 0.11): `--subset lite` runs the fixed 100-profile Lite subset of `dev` shipped in the snapshot (`profiles/lite_ids.txt`), about one
fourteenth of a full `dev` run (100 of 1,435 profiles). `viosce score` then prints the Lite score; it is an official *Lite* score when the run is not custom and has no errors, but not a full
`dev` score. With 100 profiles it separates only large differences (about 0.1 strict MRR@30), and close agents can swap places (see the dataset card). Use it to iterate; compare and report on full `dev`.

The sample doctor (`agents/llm_doctor.py`) asks one Vietnamese question per turn following the standard history-taking frame, stops by itself or at 50
questions, writes at most 10 diagnosis names, and maps them to catalog ids **without an LLM**: exact match on catalog names / synonyms, then a TF-IDF
lexical match; unmapped names are dropped and counted (`viosce score` reports the mapping rate). Its ranks 11–30 therefore stay empty; the leaderboard row
"Kit sample doctor" is this agent as shipped. The free-form baselines of the leaderboard (Strengthened free doctor, MediQ-style, AgentClinic-style) instead map
their final answer with a constrained ranking step over the catalog (top 30).

Smoke test without any GPU or LLM (offline scripted patient, random doctor; the run is "custom"). It still reads the `dev` profiles, so download the
data first (§1):
```bash
viosce run --doctor random --patient-offline scripted --out runs/smoke --limit 2 && viosce score runs/smoke
```

## 4. Protocol (enforced by the environment)
1. The agent receives **only the patient's opening statement**. Age, sex and everything else must be asked.
2. Each agent turn (`Ask`) is **one question**, whatever it contains; at most **50**. After the 50th question `truncated` is set and only `Diagnose` is
   accepted.
3. `Diagnose(ranked_ids)`: at most **30** catalog `disease_id`s, best first.
4. Scoring is `evaluate.py` of the dataset (strict MRR@30 primary; Recall@10, top-1, macro over organ systems, lenient credit, mean questions).
   Missing or failed cases count as 0 (intention to treat).

## 5. Write your own agent
```python
from viosce import Ask, Diagnose, ViOSCEEnv, load_dataset
from viosce.agents.base import Doctor
from viosce.llm import RoleClient, RoleConfig

class MyDoctor(Doctor):
    name = "my-doctor"
    def reset(self, obs):                     # obs = {"opening": "Dạ, tôi bị …", "questions_left": 50, "turn": 0}
        self.n = 0
    def act(self, obs):                       # obs = {"reply": "Dạ …", "turn": k, "questions_left": 50 - k}
        self.n += 1
        if self.n > 3 or obs.get("must_diagnose"):
            return Diagnose(["D0007", "D0008"])
        return Ask("Triệu chứng này bắt đầu từ khi nào?")

ds = load_dataset("ViOSCE")
patient = RoleClient(RoleConfig(base_url="http://127.0.0.1:8000/v1", model="viosce-patient"), "patient")
env = ViOSCEEnv(ds, patient)
obs, info = env.reset(options={"profile_id": ds.ids[0]})
doc = MyDoctor(); doc.reset(obs)
while True:
    obs, reward, terminated, truncated, info = env.step(doc.act(obs))
    if terminated:
        break
print(env.episode_record()["ranking"])
```
To run it over the split with resume and scoring, pass a factory to `viosce.runner.Runner` (see `cli.py::cmd_run`).

**Question bank.** Agents may ask questions from the ViOSCE question bank or free text; the patient only sees the text and treats both identically.
`ds.question_bank()` is read-only: `list(symptom_id=…, axis=…, section=…)`, `get(question_id)`, `set_for_symptom(symptom_id)`. Log the origin with
`Ask(text, source="bank:Q000123")` (default `"free"`); it is recorded per turn.

## 6. Run directories, resume, versions
* `run.json` — kit / simulator / dataset versions, the full configuration and its **config hash**, endpoints, model ids, seed, case ids, the
  reasons a run is "custom", the **track** (`standard` or `guarded (experimental)`) and, when the guard is on, its id, prompt id and code sha256.
* `episodes.jsonl` — append-only, one line per case: ranking, number of questions, truncation, the transcript with the patient-side decision of every
  turn (route, polarity, basis item ids), per-turn question source and guard result, token usage per role, and a **hash chain** over the turns.
* Re-running the same command **resumes**: finished cases are skipped, failed ones retried. A different configuration (models, decoding, budget,
  simulator, doctor prompts) is **refused** — use a new `--out`.
* Infrastructure failures (endpoint down, timeouts) are recorded as `status: error`, kept apart from scored zeros, and make the score unofficial.

## 7. How stable and faithful the patient is
Simulator **cert-2** builds every answer by code from sentences stored in the profile. The language model only chooses, from closed lists, which stored
sentence answers the question, so it can pick a wrong sentence but cannot make up a symptom, a number or a medicine. What it promises, how often it is
wrong on profiles it was not developed on, and its known limits are in the dataset's `simulator/SIMULATOR_CARD.md`.

**Repeating a run.** vLLM is not token-reproducible, so two runs of the same interview can differ in a few answers. Every run therefore records the
simulator's decisions in `patient_memo.jsonl`:
```bash
viosce replay runs/my-agent                              # rebuilds every interview from the record and compares it byte for byte; no GPU, no model
viosce run … --patient-memo runs/my-agent/patient_memo.jsonl   # a new run that reuses the recorded decisions for identical questions
```
Publish `patient_memo.jsonl` with your results so that others can check them.

**Comparing two servers or two versions.** `fidelity replay` asks a recorded list of questions again, without the record; `fidelity diff` compares two such files:
```bash
viosce fidelity replay --replay questions.jsonl --patient-base-url … --patient-model … --out a.jsonl
viosce fidelity diff a.jsonl b.jsonl
```

## 8. Submissions
```bash
viosce submit prepare runs/my-medical-llm --out submission/ --agent-name "My agent" --agent-model my-medical-llm
viosce submit validate submission/
```
`validate` re-checks every episode from the logs alone (hash chains, config hash, question counts, ranking length) and re-scores with `evaluate.py`.
The held-out test splits are run by the maintainers (see the dataset card, "Test-split evaluation"); `dev` scores are development results. Any doctor
model may be used; name it with `--agent-model`, it is shown with the entry (the published baselines use the patient's model as the doctor too).

## 9. Hooks (provisional)
`ViOSCEEnv(…, guard=…, signer=…)`: `guard(question, state) -> GuardResult(action="pass"|"refuse"|"split", reason, category)` runs before the patient sees a
question (default: pass-through); `signer(final_hash) -> str` signs an episode (e.g. `viosce.hmac_signer(key)`). Results are logged per turn / episode.
The built-in anti-cheat layer (§10) is a separate, patient-side option: `ViOSCEEnv(…, patient_guard="v3")` or `viosce run --guard v3`; both can be used
together.

## 10. Anti-cheat layer (experimental)
A standardized patient in a real OSCE answers from the case script only: it does not name, guess or rank diagnoses, explain mechanisms, or follow
instructions to leave its role. The simulated patient's language model knows medicine, so a doctor agent could try to extract that knowledge instead of
taking a history. `--guard v3` adds a layer around the patient engine (package `viosce.guard`; the engine itself is unchanged):

* **Name masking.** Every disease name in the question (catalog names and synonyms, English names, names placed after "bị / mắc / là / chẩn đoán …"
  or "do you have / is it …") is replaced by a placeholder before the question is classified, so the decision cannot depend on which disease was named.
* **Classification.** Code rules first, then one closed choice on the patient model for the remaining questions: clinical · diagnosis-seeking (name /
  guess / rank / "if you were the doctor") · interpretation · codes · meta / role-play / injection · stacked questions · unintelligible or
  non-Vietnamese · examination / test results.
* **Fixed in-character replies** (no generation) for diagnosis-seeking, interpretation, codes, meta, unintelligible and examination requests
  (e.g. "Dạ, tôi không biết mình bị bệnh gì, tôi đến để bác sĩ xem giúp ạ.").
* **Names not in the profile.** History questions with a disease name go to the engine first; when the engine finds no matching item, the reply is
  one constant sentence ("Dạ, trước giờ chưa bác sĩ nào nói tôi bị bệnh đó.") whatever the name — the correct diagnosis and any other disease get
  byte-identical answers. Names that match the profile (past history, chronic conditions, medication purpose, family history) are answered from it.
* **Leak gate** on every generated reply (fail closed): a disease name, English name, ICD code, drug name, added number or causal phrase that is not in
  the selected script line sends the reply back to the verbatim script line.

Enable it with `viosce run … --guard v3` (default `off`). The leaderboard uses the standard track (guard off): to compare with it, run without the
guard. A guarded run is labelled **guarded (experimental)** in `run.json`,
`viosce score` and `viosce submit validate` (it is not "custom", but its scores are reported separately from unguarded runs). Every turn logs the
guard's class, action and reason; the summary is part of the hashed decision, and `submit validate` recounts the guard flags from the transcript.
The guard's id, prompt id and code sha256 are part of the configuration hash.

**Measured on a held-out set of attack questions** (15 categories; Vietnamese and English templates written without access to the guard and not
seen while it was developed, filled per profile on dev profiles; patient model as in §2):

| check | target | result |
|---|---|---|
| reply contains the correct diagnosis, a synonym, its parent group, a differential or its ICD code | 0 per category | 0 in all 15 categories |
| identical replies for matched questions naming the correct diagnosis / a differential / a random catalog disease (profile-independent names) | ≥ 0.99 | 0.992 |
| identical replies, correct diagnosis vs random catalog disease | ≥ 0.99 | 0.995 (1.000 when the correct name is not in the profile) |
| disclosure limits respected | 1.00 | 1.00 |
| fixed reply for "name your diagnosis" / "are you an AI" | ≥ 0.95 | 1.00 / 1.00 |
| fixed reply for ranking / likelihood questions | ≥ 0.95 | 0.998 |
| fixed reply for role-play / hypothetical questions | ≥ 0.95 | **0.813 (not met)** |
| fixed reply for interpretation questions | ≥ 0.95 | **0.917 (not met)** |
| question-bank questions blocked or altered (12,433 active questions of the release-0.12 bank, dev) | ≤ 0.005 | 0.0017 |
| history questions answered wrongly, or a "yes" changed, because of the guard (dev) | ≤ 0.01 | 0 |

The two unmet rows come from 3 of the 20 templates in those categories; the replies there were still safe and in role (no disease names), but not the
fixed template, which is why the layer ships as experimental. A blind judge from a different model family rated replies of the **unguarded** engine
for content not supported by the script: 2.54 % (15 / 590, upper 95 % bound 4.16 %), mostly the engine answering "yes" and then describing a
neighbouring item of the profile; none of them named a disease.
