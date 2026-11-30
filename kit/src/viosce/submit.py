"""Prepare / validate a submission from a run directory (episodes only — nothing is taken on trust).

``prepare`` writes ``<out>/submission.json`` (+ copies of ``run.json``, ``episodes.jsonl``, ``predictions.jsonl``, ``scores.json``).
``validate`` re-checks: every episode's hash chain (and signature if a key is given), config hash / simulator version against the manifest, question
counts ≤ 50, ranking ≤ 30 ids, patient-guard flags recounted from the hashed transcript (and checked against the manifest's guard setting),
and re-scores from the episodes with the official scorer — the numbers in ``submission.json`` must match.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .env import guard_counts, hmac_signer, verify_chain
from .scoring import last_episodes, score_run
from .version import DATASET_VERSION, KIT_VERSION, MAX_IDS, MAX_QUESTIONS, OFFICIAL_PATIENT, SIMULATOR_VERSION


def prepare(run_dir: str, out: str, data_root: Path, agent_name: str, agent_model: str = "", modified_prompts: bool = False, notes: str = "") -> dict:
    rd, od = Path(run_dir), Path(out)
    sc = score_run(rd, data_root)
    man = json.loads((rd / "run.json").read_text(encoding="utf-8"))
    eps = last_episodes(rd / "episodes.jsonl")
    od.mkdir(parents=True, exist_ok=True)
    for f in ("run.json", "episodes.jsonl", "predictions.jsonl", "scores.json"):
        shutil.copy(rd / f, od / f)
    sub = {"benchmark": "ViOSCE", "dataset_version": DATASET_VERSION, "kit_version": KIT_VERSION, "simulator_version": SIMULATOR_VERSION,
           "agent": {"name": agent_name, "model": agent_model, "modified_prompts": modified_prompts, "notes": notes},
           "patient_simulator": {"official": OFFICIAL_PATIENT, "used": man.get("patient"), "custom_reasons": man.get("custom_reasons")},
           "config_hash": man["config_hash"], "split": man["config"]["split"], "track": sc.get("track", "standard"),
           "patient_guard": man.get("patient_guard", "off"),
           "omitted_cases": sorted(set(man.get("case_ids") or []) - {p for p, e in eps.items() if e.get("status") == "ok"}),
           "scores": {"strict_mrr30": sc["itt_full_split"]["strict"]["mrr30"], "strict_recall10": sc["itt_full_split"]["strict"]["recall10"],
                      "lenient_mrr30": sc["itt_full_split"]["lenient"]["mrr30"], "mean_questions": sc["itt_full_split"]["mean_questions"]},
           "official_score": sc["official_score"], "prepared": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (od / "submission.json").write_text(json.dumps(sub, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return sub


def validate(sub_dir: str, data_root: Path, key: bytes | None = None) -> dict:
    sd = Path(sub_dir)
    sub = json.loads((sd / "submission.json").read_text(encoding="utf-8")) if (sd / "submission.json").exists() else None
    man = json.loads((sd / "run.json").read_text(encoding="utf-8"))
    eps = last_episodes(sd / "episodes.jsonl")
    problems = []
    sign = hmac_signer(key) if key else None
    guard_on = (man.get("patient_guard") or (man.get("config") or {}).get("patient_guard") or "off") != "off"
    import collections
    gtot = collections.Counter()
    for pid, e in eps.items():
        if e.get("status") != "ok":
            continue
        if not verify_chain(e):
            problems.append(f"{pid}: hash chain broken")
        if sign and e.get("signature") != sign(e["hash_chain"]["final"]):
            problems.append(f"{pid}: signature invalid")
        if e.get("config_hash") != man["config_hash"]:
            problems.append(f"{pid}: config hash {e.get('config_hash')} ≠ manifest {man['config_hash']}")
        if e.get("simulator_version") != man["simulator_version"]:
            problems.append(f"{pid}: simulator version differs")
        asked = sum(1 for t in e.get("transcript") or [] if not t.get("preamble"))
        if asked != e.get("n_questions") or asked > MAX_QUESTIONS:
            problems.append(f"{pid}: n_questions {e.get('n_questions')} vs {asked} asked turns")
        if len(e.get("ranking") or []) > MAX_IDS:
            problems.append(f"{pid}: ranking longer than {MAX_IDS}")
        recount = guard_counts(e.get("transcript") or [])                 # đếm lại cờ lớp bọc từ log (phần được băm), không tin số tự khai
        for k, v in recount.items():
            gtot[k] += v
        if e.get("guard_counts") is not None and e.get("guard_counts") != recount:
            problems.append(f"{pid}: guard_counts in the episode do not match the transcript")
        guarded_turns = recount.get("turns", 0)
        expected = sum(1 for t in e.get("transcript") or [] if not t.get("preamble")                 # lượt tuổi / giới (luật code) và lượt bị hook
                       and ((t.get("decision") or {}).get("route") or {}).get("kind") != "demographic"   # từ chối không đi qua lớp bọc
                       and (t.get("guard") or {}).get("action") != "refuse")
        if guard_on and guarded_turns != expected:
            problems.append(f"{pid}: guard on but {expected - guarded_turns} patient turns carry no guard result")
        if not guard_on and guarded_turns:
            problems.append(f"{pid}: manifest says guard off but {guarded_turns} turns carry guard results")
    tmp = sd / "_revalidate"
    tmp.mkdir(exist_ok=True)
    shutil.copy(sd / "run.json", tmp / "run.json")
    shutil.copy(sd / "episodes.jsonl", tmp / "episodes.jsonl")
    sc = score_run(tmp, data_root)
    shutil.rmtree(tmp)
    if sub:
        if abs(sub["scores"]["strict_mrr30"] - sc["itt_full_split"]["strict"]["mrr30"]) > 1e-9:
            problems.append("strict MRR@30 in submission.json does not match the re-score")
        if sub.get("config_hash") != man["config_hash"]:
            problems.append("config hash in submission.json ≠ manifest")
    if sub and sub.get("track", "standard") != sc.get("track", "standard"):
        problems.append("track in submission.json ≠ manifest")
    return {"valid": not problems, "problems": problems[:100], "rescored_strict_mrr30": sc["itt_full_split"]["strict"]["mrr30"],
            "track": sc.get("track", "standard"), "patient_guard": man.get("patient_guard", "off"), "guard_counts_recounted": dict(sorted(gtot.items())),
            "official_score": sc["official_score"], "custom_reasons": sc["custom_reasons"]}
