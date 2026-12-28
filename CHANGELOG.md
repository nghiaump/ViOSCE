# Changelog

## 2.0.3 — 2026-12-28
Patch: documentation only. Two statements on the dataset card are corrected. Data, profiles, scorer, simulator, kit behaviour, reference scores and leaderboard are unchanged; scores obtained with 2.0.0 to 2.0.2 stay valid.

- Corrected: release 2.0.2 reported the Bank doctor 0.023 strict MRR@30 below the Kit sample doctor on full `dev`, from one run of each. With a second run of each agent the difference is 0.010 (97.5 % interval -0.028 to +0.009), so no difference is established.
- Corrected: the card said that two runs of one agent differ by less than 0.013 strict MRR@30 on full `dev`. That value was estimated from ViOSCE-Lite and is too low: two unchanged runs of the Bank doctor differed by 0.018. The card now gives a rough limit of 0.03 between single runs and 0.02 between means of two runs.
- Advice: run each agent at least twice before reporting a small difference.
- Authorship manifest of release 2.0.3 (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file, independently timestamped): `a8ae76f54a5af34f925d4b54f9b5f62e3bf08f72713086b2d241d11b27018ee3`.
- Authorship manifest of release 2.0.0 (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file, independently timestamped): `63e225c2c6299cc4b157978d7c0baf999ab9612132726b3b2a9a548c1a4acb2c`.

## 2.0.2 — 2026-12-25
Patch: one development reference value corrected and one added. The leaderboard, data, profiles, scorer, simulator and kit behaviour are unchanged; scores obtained with 2.0.0 and 2.0.1 stay valid.

- Corrected: the `dev` reference of MediQ-style (300 profiles, not part of the leaderboard) was 0.176 strict MRR@30. In that run 172 of the 300 interviews had ended early because calls to the model server failed. Two complete runs of the same code on the same profiles give 0.289 and 0.254 (2 and 4 interviews ended by failed calls). `leaderboard/dev_per_case.jsonl` now holds the first of these two runs, so `viosce compare` against MediQ-style changes.
- Checked: the test runs of the leaderboard are not affected (MediQ-style: failed calls ended 3 of 560 interviews).
- Added: the Bank doctor on the full `dev` split with the default patient (1,435 profiles, strict MRR@30 0.290 [0.254, 0.327]; before, only ViOSCE-Lite). It is 0.023 [0.003, 0.042] below the Kit sample doctor. Its per-profile scores are in `leaderboard/dev_per_case.jsonl`, so `viosce compare` can use all 1,435 profiles.
- Clarified: ViOSCE-Lite does not always keep the `dev` order of close agents. Two Lite runs put the Bank doctor above the Kit sample doctor. Use Lite to iterate, and full `dev` to compare agents.
- Authorship manifest of release 2.0.2 (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file, independently timestamped): `7db41ca4084ee0290ceaf269cf3c25f42e14495a9860a30063a6ab07ee531f37`.
- Authorship manifest of release 2.0.0 (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file, independently timestamped): `63e225c2c6299cc4b157978d7c0baf999ab9612132726b3b2a9a548c1a4acb2c`.

## 2.0.1 — 2026-12-23
Patch: the kit runs on Python 3.10 and 3.11 again. Scores obtained with 2.0.0 stay valid and can be compared with scores obtained with 2.0.1.

- Fixed: in 2.0.0 the module of the default patient (cert-2) used a string syntax that only Python 3.12 and later accept, although the kit declares Python 3.10 or later. On Python 3.10 and 3.11 `viosce run` stopped with a SyntaxError before the first interview.
- The patient itself is unchanged: the syntax trees of `cert.py` and `cert2.py` are identical to those of 2.0.0, so prompts and answers are the same.
- Data, profiles (public and held-out), scorer, simulator (cert-2), reference results and leaderboard are identical to 2.0.0.
- Authorship manifest of release 2.0.1 (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file, independently timestamped): `3304706364d3a32f9d5ec7b153b703eb7dd85c3a4acd4bb4ba72bd5a85196772`.
- Authorship manifest of release 2.0.0 (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file, independently timestamped): `63e225c2c6299cc4b157978d7c0baf999ab9612132726b3b2a9a548c1a4acb2c`.

## 2.0.0 — 2026-12-23
Major version: the default simulated patient, the public `dev` split and three field layouts change. Scores obtained with 1.x are not comparable with scores obtained with 2.0.0; report the simulator name with every score.

**Simulated patient**
- The default simulator is now **cert-2** (1.x: r10L-2). Code builds every answer from sentences stored in the profile; the language model only picks, from closed lists, which stored sentence answers the question.
- Fixed: when a profile stored several statements on the same axis of a finding, only the last one could be spoken. All of them can now be spoken.
- Medicines, allergies, family and past history, habits, occupation, age and impact on daily life are answered by table lookup, without the language model.
- A question about the details of a symptom that the profile records as absent is answered "I do not have …" instead of "I am not sure". A question with two ideas gets an answer to the first one, and the patient names the part that is still open.
- Questions typed without diacritics or in common shorthand are restored before they are read. An English medical term without a Vietnamese equivalent is met with a request for plainer words, not with a denial.
- How reliable the patient is, measured on `dev` profiles whose interviews were not inspected during development: `simulator/SIMULATOR_CARD.md`. `viosce run --simulator r10L-2` reproduces the 1.x condition.

**Data**
- `dev`: 1,435 profiles (1.x: 1,152). The 283 new profiles cover presentations that were missing or rare, add patients with a background drug or food allergy, and are listed in `profiles/dev_metadata.jsonl` like the others. The ViOSCE-Lite ids are unchanged.
- Question bank: 287 questions that were written as labels or carried an editor's note are now proper questions; the symptom link of 2,232 questions is corrected (`related_symptom_id`, filled by text matching in 1.x). Question ids and meanings are unchanged.
- 150 profiles are corrected where the patient's statements disagreed with each other or with a finding recorded as absent, or were ambiguous (77 absent findings removed, 87 wordings changed). Diagnoses, credit sets and profile ids are unchanged.
- `key.bank_answers`: 316 answers in 239 profiles that said "no" although the patient's statements say otherwise now point to the statement. The simulator never reads this field.
- Held-out splits: the same 560 profiles, checked with the same automated procedure, which used no system's output or score. 149 profiles were corrected, 96 of them only in `key.bank_answers`; none was removed, and ids, diagnoses and credit sets are unchanged. Test scores of 2.0.0 are computed on the corrected version; the leaderboard of 1.x keeps the earlier one.
- `age_band` in `profiles/dev_metadata.jsonl` now follows the age in the profile (12 rows differed).
- Layout, **breaking**: `questions.points_to`, `key.bank_answers` and `key.separating` were objects with data-dependent keys; they are now lists of rows with fixed fields, so every table loads with one schema.
- New: JSON Schemas (`schema/`), Croissant metadata with the Responsible AI fields (`croissant.json`), a datasheet (`DATASHEET.md`), the simulator card and quality statistics (`stats/`).

**Kit and leaderboard**
- Kit 2.0.0: cert-2 by default, `viosce replay` (rebuilds a run without a GPU from its record of simulator decisions), a sample doctor that asks only question-bank questions (`--doctor bank`).
- The leaderboard rows were run on release 1.4.0 with simulator r10L-2 and are kept as they are. The scorer is unchanged.
- New: reference results of the kit's own doctors with cert-2 on the held-out splits, `dev` and ViOSCE-Lite (dataset card), and their per-profile `dev` scores in `leaderboard/dev_per_case.jsonl`. The new field `simulator_version` names the patient of each row, and `viosce compare` uses only rows with the same patient as the run.
- Corrected: the token use of the sample doctor and the patient stated in 1.x (19,400 and 15,500 prompt tokens per case) was too low. The run logs give about 62,500 and 35,800 with r10L-2; the card now states the counts for cert-2.

## 1.5.1 — 2026-12-07
- Hosted patient (ViOSCE Playground endpoint): an identical request now always gets the same answer. The endpoint keeps the first patient answer to each request at temperature 0, under a one-way hash of the request and the patient version, and returns it for later identical requests, also while the patient model is paused; such repeats do not count against the daily budget. Prompts, your doctor's questions, keys and IP addresses are not stored.
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 through 1.5.0.
- Kit 1.5.1: version numbers and the same privacy note in the README; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `4f43f6a398465798e9f762d9c2127967b37a13b3bccaaf290c113763c92063a3`.

## 1.5.0 — 2026-12-05
- Leaderboard: official numbers. The seven leaderboard agents were re-run in one batch on release 1.4.0, the validation freeze (disease and symptom catalogs and question bank validated by physicians), on the 560 held-out profiles (`test_seen` 362, `test_unseen` 198). Agents, configurations and analysis were registered before the run, and the test splits were scored once with the unchanged scorer. These numbers replace the preview numbers, which came from the maintainers' runs on the resources released as 0.12, before the validation.
- GRACE is higher than each of the five baselines on `test_seen`, `test_unseen` and all test profiles after Holm correction (strict MRR@30, paired bootstrap over diseases); the full table adds an all-test column, lenient scores on both splits and the paired differences.
- `dev` and ViOSCE-Lite: the development reference from the preview run, now in a separate table; `leaderboard/dev_per_case.jsonl` is unchanged.
- Data, profiles (public and held-out), scorer and simulator (r10L-2) are identical to 1.0.0 through 1.4.0.
- Kit 1.5.0: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `d7642ed273f51b7b954b0e73ab5507fe236232647b15173e44a7a10efdfa37af`.
- Superseded preview leaderboard (strict MRR@30; runs on the 0.12 resources), kept for reference. A difference between a preview row and the official row combines run-to-run variation with the effect of the validated release; it is not a test of either.

  | agent | `test_seen` | `test_unseen` |
  |---|---|---|
  | GRACE | 0.460 | 0.428 |
  | Kit sample doctor | 0.271 | 0.261 |
  | MediQ-style | 0.240 | 0.218 |
  | Strengthened free doctor | 0.221 | 0.229 |
  | Bank doctor (LLM + question bank) | 0.218 | 0.199 |
  | AgentClinic-style | 0.179 | 0.217 |
  | No questions (floor) | 0.106 | 0.059 |

## 1.4.0 — 2026-12-04
- Validation freeze: this version is the fixed reference for re-running results on the physician-validated catalog and question bank. It includes every physician review received by the freeze (2026-12-04, 12:00 UTC+7); reviews received later go into a later version, with a note on what changed.
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 through 1.3.3: the reviews received by the freeze were already applied in 1.0.0.
- Kit 1.4.0: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `f75d4ac0c785cac4320af1dacd93e5c80fa58c32939e0ee1d5c093911889860a`.

## 1.3.3 — 2026-12-03
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 through 1.3.2.
- Documentation: *Construction and quality control* now states the sources of the catalog and question bank precisely: study materials that Vietnamese medical students and physicians share publicly for learning, including handwritten notes, which the author collected, compiled, adapted and normalised; the released catalogs, question bank and profiles are this compilation, contain no passages of the source materials, and the source materials are not redistributed. The earlier sentence also said "the authors"; ViOSCE has one author.
- Kit 1.3.3: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `468f15545ba5e5baf319d702312d5c5a918b6c3222afe142ab3ebb3fa5d2e9d2`.

## 1.3.2 — 2026-12-03
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 through 1.3.1.
- Documentation fix: 1.3.1 said the released files let others *repeat* the comparison. That overstated it: the runner for GRACE's live interviews and the re-implemented baselines are not released. The card and README now say what can be checked independently — GRACE's `dev` row from the GRACE reference files, and the Kit sample doctor, the floor or any new agent with the hosted patient and the public scorer.
- Kit 1.3.2: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `48511667e7e7a9c9b548722e105ba31bfe09fc17e079d1f1f9560bf1acf3bf5f`.

## 1.3.1 — 2026-12-03
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 through 1.3.0.
- Documentation: the dataset card and the GitHub README gain a section *Checks on GRACE's lead*. GRACE is the author's method and asks from the question bank the profiles were written against; the section gathers the checks already run on its lead — the Bank doctor (same bank, no GRACE reasoning) scores within or below the range of the free-form agents; the pre-registered fallback sensitivity analysis (moved there); a pre-registered replay in which the five baselines that ask questions write their own diagnoses (GRACE still leads on both held-out splits, every 95% CI above 0); and the CPU rebuild of the GRACE reference files — and how others can repeat the comparison. Limitations add a *Same author* note.
- Kit 1.3.1: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `01eff7237ac6e4809ec8b5448bcc9b127cab72ca424c19b1507614223150a4dc`.

## 1.3.0 — 2026-12-02
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 through 1.2.1.
- [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground), play mode: after you submit, the result shows GRACE's reference result on the same patient — the strict and lenient rank of the gold diagnosis in each of GRACE's two decision rounds, its top 10 next to yours, and, on request, the whole interview GRACE held and the record it accumulated (positive and negative findings, symptom features by axis, other answers). These come from the published `dev` traces in [GRACE reference](https://huggingface.co/nghiaump/GRACE-reference) 0.12.0, the same run as the GRACE leaderboard row (strict RR@30 rebuilt from the traces matches `leaderboard/dev_per_case.jsonl` on all 1,152 profiles). The result also adds score tiles and rank bars for you and every leaderboard agent.
- Play mode interface: avatars, a question meter, a thinking indicator while the patient answers, generic starter questions for the first turns, a numbered diagnosis list; dark mode and reduced-motion settings are respected.
- Kit 1.3.0: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `1c1a4f2c833cd9b1b2a6c5d58a8ca3d0a1557615b0ccacd5bc3b9055e8bf1a48`.

## 1.2.1 — 2026-12-02
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0, 1.1.0 and 1.2.0.
- Fix, [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground): with the Space sign-in, entering play mode (since 1.2.0) and creating a patient API key (since 1.1.0) failed for every account; play mode reported an expired session. The patient API refused Hugging Face sign-in tokens longer than 512 characters, and the tokens issued by the Space sign-in are longer. Keys already issued were not affected. The length check now only guards the request size (the token itself is verified with Hugging Face), and the play page shows the real sign-in error instead of "session expired".
- Kit 1.2.1: version numbers only; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `2c4e7e225f3e131624bc1f8a7e2adec3e6fd77dc9663b2f1448622fbb89c25ec`.

## 1.2.0 — 2026-12-02
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0 and 1.1.0.
- Play mode on the [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) Space: with an account that has access to this dataset, take the doctor's seat in the browser. Pick one of the 1,152 `dev` profiles (filters: opening complaint, specialty, sex, age band), interview the official patient in Vietnamese (up to 50 questions; same simulator as the kit, with the patient guard `v3` on), submit up to 30 ranked diagnoses from the catalog, and see the strict and lenient rank of the gold diagnosis next to the leaderboard agents' ranks on the same profile. Saving a game is opt-in and anonymous.
- Kit 1.2.0: version numbers and a pointer to play mode in the README; pins, simulator and scorer unchanged.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `f3eda8570cb8adbf33a7f423b9f882b88257908ded47dc059a589fe0e22f83ea`.

## 1.1.0 — 2026-12-02
- Data, profiles (public and held-out), scorer, simulator (r10L-2) and leaderboard numbers are identical to 1.0.0; this release changes the kit and the documentation.
- Hosted official patient: the [ViOSCE Playground](https://huggingface.co/spaces/nghiaump/ViOSCE-playground) Space issues a free patient API key to accounts with access to this dataset; `viosce run --patient-hosted` uses it, and such runs are official. No GPU is needed when the doctor is a hosted LLM.
- Kit 1.1.0: finds a snapshot in the working directory (or `./ViOSCE`) as well as `$VIOSCE_DATA`; the patient's API key is never taken from `OPENAI_API_KEY`; new doctor options for hosted APIs (`--doctor-no-seed`, `--doctor-token-param max_completion_tokens`, `--doctor-ask-tokens`, `--doctor-decide-tokens`); `viosce score` explains its intention-to-treat denominator; `configs/patient_official.json` names simulator r10L-2.
- Documentation: downloads with `hf auth login` / `hf download` (the `huggingface-cli` command is gone from current `huggingface_hub`); one `vllm serve` command everywhere; ViOSCE-Lite is about 1/11 of a `dev` run; run times, `dev_per_case.jsonl` coverage and simulator-fidelity numbers updated to the current release; how the kit decides that a run is official; how the Kit sample doctor maps its diagnoses (at most 10, no LLM) versus the free-form baselines (constrained ranking, top 30); the leaderboard uses the unguarded track; comparability with the leaderboard run on the 0.12 resources; doctor-model and token-cost notes for hosted LLMs; a glossary of the leaderboard terms; which DOI to cite.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `a271d80b66e26efb10c7a502890fcad0d7002d03d864a945b62a55df5e9cff36`.
- Card (updated 2026-12-02, data unchanged): a ViOSCE Playground section (hosted official patient: steps, what runs where, limits, fair use, privacy).

## 1.0.0 — 2026-11-30
- The disease and symptom catalogs and the question bank were validated by qualified physicians. The simulated patient profiles are being sent for physician review.
- Question bank after the review (7 questions merged into broader questions, 1 removed, 4 reworded, 1 given a precondition with a new history question; the Bleeding and Pus discharge sets now start from the site question and continue with the site-specific set where one exists). The disease catalog and the symptom catalog keep every id, so the scoring rules, credit sets and leaderboard numbers are unchanged.
- New columns: `question_sets.entry_question_id` (the question to ask first) and `questions.delegates_by_value` (site value ⇒ site-specific symptom set); `review_status` is filled for catalog and question-bank rows.
- Profiles: answer keys of 395 profiles (public and held-out) re-pointed to the merged questions; no profile text changed. Kit pins updated to this release; simulator unchanged (r10L-2).
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `67e1fa2d974845381804d017d1d9bb1f6b49221fe6b34c16ac7edfcd2b107d8d`.
- Card (updated 2026-12-01, data unchanged): an at-a-glance table, a compact results table and new figures (task overview, results, data); long sections folded. Data, profiles, kit, scorer and leaderboard files are byte-identical to 1.0.0.

## 0.12.2-preview — 2026-11-30
- Author shown in one form — Dai-Nghia Nguyen, University of Science, Vietnam National University Ho Chi Minh City, ORCID 0009-0001-8575-5634 — in `LICENSE`, the card, the access conditions, the kit notice and the citation metadata. Data files, simulator, scorer and leaderboard numbers unchanged from 0.12.0-preview.
- Card (updated 2026-11-30, data unchanged): authorship section expanded (scope of the work, CRediT contributions, what the copyright covers, credit line and moral rights, evidence of authorship); link to the gated GRACE reference.
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `297733209bea6e4992e1c8be595fe1e828b0ecbc23d95c289b2b3af22fbff9d1`.

## 0.12.1-preview — 2026-11-30
- Code, scorer and leaderboard (no patient profiles) also published on GitHub (https://github.com/nghiaump/ViOSCE), archived on Zenodo (DOI [10.5281/zenodo.24672205](https://doi.org/10.5281/zenodo.24672205)). Data files, simulator, scorer and leaderboard numbers unchanged from 0.12.0-preview.
- Card: the test-split evaluation paragraph points to the kit; the release notes use the name ViOSCE only; copyright notice added to `LICENSE`, the card and the access conditions; the construction section states the author's design of the profiles (schema, rubric, acceptance criteria, case mix).
- Authorship manifest (SHA-256 of every data, profile — including the held-out splits —, code and authoring-record file of this release, independently timestamped): `6d03ea0a5472b05ffba7ea4bc7deb606f405817c1bdd8292e25286e5f4577d89`.

## 0.12.0-preview — 2026-11-30
- Leaderboard re-run on the expanded test splits (`test_seen` 362, `test_unseen` 198) and all 1,152 `dev` profiles: seven agents (GRACE, Strengthened free doctor, MediQ-style, AgentClinic-style, Bank doctor, Kit sample doctor, no-question floor), one pre-registered run, simulator r10L-2 for every agent. `test_seen` is the primary column. Earlier leaderboard numbers (0.9.x–0.11.x, simulator r10L-1, 150 / 276 test profiles) are superseded.
- The kit sample doctor and the floor were run through the public kit (`kit/`, simulator r10L-2). Before that run the kit's simulator was checked against the maintainers' simulator on 80 replayed `dev` interviews (pre-registered; agreement of the patient's decisions within 0.01 of the maintainers' re-run agreement for both agent families).
- `leaderboard/dev_per_case.jsonl` now covers every `dev` profile for the seven agents (MediQ-style: its 300-profile subset).
- Kit: the maintainers' fidelity replay (`kit/src/viosce/fidelity.py`) can resume after an interruption; the patient simulator, scorer and interview protocol are unchanged (kit 0.11.1, simulator r10L-2).

## 0.11.3-preview — 2026-11-27
- New table `disease_relations` (`same_as` and `accept`): the reviewed relations behind the credit rule, so that `credit_strict` / `credit_lenient` can be recomputed from the released tables alone (checked for every `dev` profile).

## 0.11.2-preview — 2026-11-27
- Card: figures (task, splits by organ system, opening complaints, demographics, leaderboard with 95% CIs, recall@k, Lite vs dev), an animated excerpt of one `dev` interview, badges; the quality-control paragraph now states which reviewer passes each release used.

## 0.11.1-preview — 2026-11-27
- Per-profile scores of every leaderboard agent on the 628 `dev` profiles of 0.10 (`leaderboard/dev_per_case.jsonl`) and `viosce compare` (kit 0.11.1): paired comparison of your run with GRACE and the baselines, 95% CI by bootstrap over diseases.

## 0.11.0-preview — 2026-11-27
- `dev` expanded to 1,152 profiles / 362 diseases (was 628 / 295); every `dev` disease has a held-out `test_seen` patient (362 profiles); `test_unseen` 198 profiles. The 628 `dev` profiles of 0.10 are listed in `profiles/dev_v010_ids.txt` (the leaderboard's `dev` column).
- ViOSCE-Lite: split `lite` (100 profiles) and `viosce run --subset lite`, with its pre-registered rank check.
- Leaderboard: Lite column and three `dev` reference points (no-question floor, the kit's sample agent, LLM + question bank).

## 0.10.1-preview — 2026-11-26
- How to run both roles (patient + doctor) on ONE 24 GB GPU, with measured time and tokens (card + `kit/README.md` §2b).

## 0.10.0-preview — 2026-11-26
- Evaluation kit `kit/` (Apache-2.0): standalone patient simulator r10L-1, interview environment, sample agents, scorer, run directories with hash chains, submission validator; release checks on the card.
- Experimental anti-cheat layer for the patient (`--guard v3`, off by default) with its measured results.

## 0.9.10-preview — 2026-11-26
- Simulator limitations extended: false "yes" for absent findings asked in non-bank wording; poor handling of Vietnamese without diacritics / heavy abbreviations (advice: write questions with diacritics).

## 0.9.9-preview — 2026-11-26
- Known simulator limitation stated on the card: free-form questions are understood less reliably than question-bank phrasing, which disadvantages free-form agents; a revised simulator is in preparation.

## 0.9.8-preview — 2026-11-26
- `test_seen` results added to the leaderboard (276 profiles; strict primary, lenient secondary); simulator-fallback sensitivity extended to `test_seen`.

## 0.9.7-preview — 2026-11-26
- **Name: ViOSCE (Vietnamese Outpatient Simulated Clinical Encounters).** Repository moved to `nghiaump/ViOSCE` (the old URL redirects). Repository history was squashed at the rename; earlier preview versions are listed below.
- Scope statement corrected: all simulated patients are adults; the catalog keeps paediatric, neonatal and pregnancy-specific diseases as candidate diagnoses. Canary string prefix changed to `VIOSCE` (GUID unchanged). Data files otherwise unchanged.

## 0.9.6-preview — 2026-11-26
- Leaderboard: status line moved above the table; simulator-fallback sensitivity analysis added.

## 0.9.5-preview — 2026-11-26
- Preview leaderboard: GRACE, MediQ-style v2, FREE+ and AgentClinic-style on `test_unseen` and `dev` (strict primary, lenient secondary, macro over organ systems, mean questions); `leaderboard/leaderboard.json`. `test_seen` results follow.

## 0.9.4-preview — 2026-11-25
- `test_seen` finalised: 362 held-out profiles (one new patient for each of 362 `dev` diseases); per-system counts added to the coverage table. Released files unchanged.

## 0.9.3-preview — 2026-11-25
- Split and field names standardised: `public` ⇒ `dev`; held-out profiles are `test_unseen` (diseases absent from `dev`) and `test_seen` (new patients for `dev` diseases, in preparation); config `cases` ⇒ `case_metadata` with `gold_*`, `organ_system` (English slugs), `opening_complaint`, `age_band` (`18-39`, `40-64`, `65+`); slot severity values `mild` / `moderate` / `severe`.
- Profiles' clinical content and knowledge tables unchanged.

## 0.9.2-preview — 2026-11-25
- Primary metric is now **strict** (gold, synonyms, merged and reviewed accepted ids); the previous rule (plus direct parent group) is reported as **lenient**. `cases` gains `credit_strict` / `credit_lenient`.
- Macro average over organ systems added; one agent turn = one question, early stopping allowed.
- `evaluate.py` (official scorer) and `simulator/PROMPTS.md` (patient-simulator procedure, model and verbatim prompts) released.
- Column schema for every table; hidden-split description no longer states its disease composition; hidden-split submission terms.
- Profiles and knowledge tables unchanged.

## 0.9.1-preview — 2026-11-25
- Public, gated (automatic approval after accepting the access conditions). Author and affiliation added to the card and citation. Data files unchanged from 0.9.0-preview.

## 0.9.0-preview — 2026-11-25
- First preview (private): knowledge tables, 1152 public profiles; 198 held-out profiles. Physician validation in progress.
