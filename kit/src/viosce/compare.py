"""`viosce compare <run_dir>`: paired comparison of your run with the published per-case scores of GRACE and the baselines.

The dataset ships ``leaderboard/dev_per_case.jsonl`` (release >= 0.11.1): strict / lenient reciprocal rank and strict hit@10 of every published agent on
each ``dev`` profile it was run on, scored with the official ``evaluate.py``. Your run is scored with the same code, restricted to the profiles both
runs cover (attempted cases without a prediction count as 0), and the difference is reported with a 95% confidence interval from a paired bootstrap over
diseases (profiles of the same disease are resampled together). Lite runs (``--subset lite``) are covered too.

Scores depend on the patient simulator, so a run is compared only with published rows obtained with the same simulator (field ``simulator_version``; rows
without it are r10L-2). When there are none, the other rows are shown with a warning.
"""
from __future__ import annotations

import collections
import json
import random
from pathlib import Path

from .data import read_jsonl
from .scoring import last_episodes, load_evaluate, predictions

N_BOOT, SEED = 10000, 20261127


def _paired(diff_by_cluster: dict, n: int, nb: int = N_BOOT, seed: int = SEED) -> tuple:
    cl = sorted(diff_by_cluster)
    rng = random.Random(seed)
    est = sum(sum(v) for v in diff_by_cluster.values()) / n
    bs = []
    for _ in range(nb):
        s = [diff_by_cluster[cl[rng.randrange(len(cl))]] for _ in cl]
        bs.append(sum(sum(v) for v in s) / sum(len(v) for v in s))
    bs.sort()
    return est, bs[int(0.025 * nb)], bs[int(0.975 * nb) - 1]


def compare(run_dir: Path, data_root: Path, metric: str = "strict_rr30", nb: int = N_BOOT) -> dict:
    ref_f = Path(data_root) / "leaderboard" / "dev_per_case.jsonl"
    if not ref_f.exists():
        raise SystemExit("this snapshot has no leaderboard/dev_per_case.jsonl (published per-case scores ship with dataset 0.11.1 and later)")
    run_dir = Path(run_dir)
    man = json.loads((run_dir / "run.json").read_text(encoding="utf-8")) if (run_dir / "run.json").exists() else {}
    if man.get("split", "dev") != "dev":
        raise SystemExit("compare works on dev runs only")
    eps = last_episodes(run_dir / "episodes.jsonl")
    ev, _ = load_evaluate(Path(data_root))
    cat = {d["disease_id"]: d for d in ev.read_jsonl(Path(data_root) / "data" / "diseases.jsonl")}
    meta = {m["profile_id"]: m for m in ev.read_jsonl(Path(data_root) / "profiles" / "dev_metadata.jsonl")}
    mine_rank = {p["profile_id"]: p for p in predictions(eps)}
    attempted = set(man.get("case_ids") or eps)
    key = {"strict_rr30": "credit_strict", "lenient_rr30": "credit_lenient", "strict_hit10": "credit_strict"}[metric]
    mine = {}
    for pid in attempted:
        if pid not in meta:
            continue
        p = mine_rank.get(pid)
        lst = [] if (not p or (p.get("n_questions") or 0) > ev.MAX_QUESTIONS) else ev.clean_ranking((p.get("ranking") or [])[:ev.MAX_IDS], cat, collections.Counter())
        g = set(meta[pid][key])
        mine[pid] = ev.hit(lst, g, 10) if metric == "strict_hit10" else ev.rr(lst, g)
    sim = man.get("simulator_version") or (man.get("config") or {}).get("simulator_version") or "r10L-2"
    rows_ = list(read_jsonl(ref_f))
    same = [r for r in rows_ if r.get("simulator_version", "r10L-2") == sim]
    ref = collections.defaultdict(dict)
    for r in same or rows_:
        ref[r["agent"]][r["profile_id"]] = (r[metric], r["gold_disease_id"])
    out = {"metric": metric, "your_cases": len(mine), "simulator_version": sim, "same_simulator": bool(same), "agents": []}
    for agent, rows in ref.items():
        common = sorted(set(mine) & set(rows))
        if not common:
            continue
        by = collections.defaultdict(list)
        for pid in common:
            by[rows[pid][1]].append(mine[pid] - rows[pid][0])
        est, lo, hi = _paired(by, len(common), nb)
        out["agents"].append({"agent": agent, "n_common": len(common), "n_diseases": len(by),
                              "theirs": round(sum(rows[p][0] for p in common) / len(common), 4), "yours": round(sum(mine[p] for p in common) / len(common), 4),
                              "diff_yours_minus_theirs": round(est, 4), "ci95": [round(lo, 4), round(hi, 4)],
                              "resolved": lo > 0 or hi < 0})
    if not out["agents"]:
        raise SystemExit("no profiles in common with the published per-case scores")
    out["agents"].sort(key=lambda a: -a["theirs"])
    return out


def table(rep: dict) -> str:
    lines = [f"{rep['metric']} on the profiles both runs cover (paired bootstrap over diseases, {N_BOOT:,} resamples)",
             f"{'agent':<22} {'n':>5} {'theirs':>7} {'yours':>7} {'yours-theirs':>13}  95% CI"]
    if not rep.get("same_simulator", True):
        lines.insert(0, f"WARNING: your run used simulator {rep['simulator_version']}; the published rows used another one. The scores are not comparable.")
    for a in rep["agents"]:
        lines.append(f"{a['agent']:<22} {a['n_common']:>5} {a['theirs']:>7.3f} {a['yours']:>7.3f} {a['diff_yours_minus_theirs']:>+13.3f}  "
                     f"[{a['ci95'][0]:+.3f}, {a['ci95'][1]:+.3f}]{'' if a['resolved'] else '  (CI includes 0)'}")
    return "\n".join(lines)
