#!/usr/bin/env python3
"""ViOSCE official scorer (standard library only).

Usage:
    python evaluate.py --predictions predictions.jsonl [--data <dataset snapshot dir>] [--out scores.json]

predictions.jsonl — one line per profile:
    {"profile_id": "B1-D0007-1", "ranking": ["D0007", "D0123", ...], "n_questions": 17}

Rules (dataset card, "Task and evaluation protocol"):
  * ranking: at most 30 catalog disease ids, best first. Retired ids are mapped through `replaced_by`. Ids not in the catalog are dropped and counted.
    Only the first 3 group ids (kind = "group") are kept; later group ids are removed before scoring.
  * n_questions: number of agent turns (each turn counts as one question, whatever it contains). More than 50 ⇒ the case scores 0 and is flagged.
  * Missing profiles score 0 (intention to treat).
  * strict (primary): credit for the gold id, catalog synonyms, merged ids and reviewed accepted ids (`credit_strict` in `case_metadata`).
    lenient (secondary): additionally the gold disease's direct parent group (`credit_lenient`).
  * Reported per metric: MRR@30, Recall@10, top-1, recall curve k = 1..10, macro average over organ systems; plus mean questions per case.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

MAX_IDS, MAX_GROUPS, MAX_QUESTIONS = 30, 3, 50


def read_jsonl(p: Path) -> list:
    with p.open(encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def current_id(d: str, cat: dict) -> str:
    seen = set()
    while d in cat and cat[d].get("replaced_by") and d not in seen:
        seen.add(d)
        d = cat[d]["replaced_by"]
    return d


def clean_ranking(ranking: list, cat: dict, stats: collections.Counter) -> list:
    out, n_groups = [], 0
    for d in ranking or []:
        d = current_id(str(d).strip(), cat)
        if d not in cat:
            stats["unknown_ids_dropped"] += 1
            continue
        if cat[d].get("kind") == "group":
            n_groups += 1
            if n_groups > MAX_GROUPS:
                stats["group_ids_over_cap_dropped"] += 1
                continue
        out.append(d)
    return out


def rr(ranking: list, gold: set, k: int = MAX_IDS) -> float:
    return next((1.0 / (i + 1) for i, d in enumerate(ranking[:k]) if d in gold), 0.0)


def hit(ranking: list, gold: set, k: int) -> float:
    return float(any(d in gold for d in ranking[:k]))


def block(cases: list, rank: dict, key: str) -> dict:
    n = len(cases)
    r = {c["profile_id"]: rank.get(c["profile_id"], []) for c in cases}
    g = {c["profile_id"]: set(c[key]) for c in cases}
    ids = list(r)
    by_sys = collections.defaultdict(list)
    for c in cases:
        by_sys[c["organ_system"]].append(c["profile_id"])
    per_sys = {s: {"n": len(v), "mrr30": round(sum(rr(r[i], g[i]) for i in v) / len(v), 4), "recall10": round(sum(hit(r[i], g[i], 10) for i in v) / len(v), 4)}
               for s, v in sorted(by_sys.items())}
    return {"mrr30": round(sum(rr(r[i], g[i]) for i in ids) / n, 4), "recall10": round(sum(hit(r[i], g[i], 10) for i in ids) / n, 4),
            "top1": round(sum(hit(r[i], g[i], 1) for i in ids) / n, 4),
            "recall_curve_k1_10": [round(sum(hit(r[i], g[i], k) for i in ids) / n, 4) for k in range(1, 11)],
            "mrr30_macro_organ_system": round(sum(v["mrr30"] for v in per_sys.values()) / len(per_sys), 4),
            "recall10_macro_organ_system": round(sum(v["recall10"] for v in per_sys.values()) / len(per_sys), 4), "by_organ_system": per_sys}


def evaluate(pred_path: Path, data: Path) -> dict:
    cat = {d["disease_id"]: d for d in read_jsonl(data / "data" / "diseases.jsonl")}
    cases = read_jsonl(data / "profiles" / "dev_metadata.jsonl")
    known = {c["profile_id"] for c in cases}
    stats, rank, nq, errors = collections.Counter(), {}, {}, []
    for i, p in enumerate(read_jsonl(pred_path), start=1):
        pid = p.get("profile_id")
        if pid not in known:
            errors.append(f"line {i}: unknown profile_id {pid!r}")
            continue
        if pid in rank:
            errors.append(f"line {i}: duplicate profile_id {pid}")
            continue
        lst = p.get("ranking") or []
        if len(lst) > MAX_IDS:
            errors.append(f"line {i}: {pid} ranking has {len(lst)} ids (max {MAX_IDS})")
            continue
        q = p.get("n_questions")
        if not isinstance(q, int) or q < 0:
            errors.append(f"line {i}: {pid} n_questions must be a non-negative integer")
            continue
        nq[pid] = q
        if q > MAX_QUESTIONS:
            stats["cases_over_question_budget"] += 1
            rank[pid] = []
            continue
        rank[pid] = clean_ranking(lst, cat, stats)
    if errors:
        raise SystemExit("invalid predictions:\n" + "\n".join(errors[:50]))
    stats["profiles_missing"] = len(known - set(rank))
    return {"benchmark": "ViOSCE", "split": "dev", "n_cases": len(cases), "strict": block(cases, rank, "credit_strict"),
            "lenient": block(cases, rank, "credit_lenient"), "mean_questions": round(sum(nq.values()) / len(nq), 2) if nq else None,
            "counts": dict(stats)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--predictions", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=Path(__file__).resolve().parent, help="dataset snapshot directory (default: this file's directory)")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    rep = evaluate(a.predictions, a.data)
    txt = json.dumps(rep, ensure_ascii=False, indent=1)
    if a.out:
        a.out.write_text(txt + "\n", encoding="utf-8")
    s, l = rep["strict"], rep["lenient"]
    print(f"strict  MRR@30 {s['mrr30']:.4f}  R@10 {s['recall10']:.4f}  macro-system MRR@30 {s['mrr30_macro_organ_system']:.4f}", file=sys.stderr)
    print(f"lenient MRR@30 {l['mrr30']:.4f}  R@10 {l['recall10']:.4f}  mean questions {rep['mean_questions']}", file=sys.stderr)
    if not a.out:
        print(txt)
