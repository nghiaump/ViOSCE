"""Scoring = the dataset's official ``evaluate.py`` (loaded from the snapshot when its sha256 matches, else the identical copy shipped in the kit).

Predictions are built from ``episodes.jsonl`` only (last record per profile). Episodes with an infrastructure error are NOT scored as zeros
silently: they count as missing (intention to treat, as ``evaluate.py`` does) and are reported separately; a run with errors or missing
cases is not an official score.
"""
from __future__ import annotations

import collections
import importlib.util
import json
import shutil
import tempfile
from pathlib import Path

from .data import read_jsonl, sha256_file
from .version import DATASET_FILES


def load_evaluate(data_root: Path):
    p = Path(data_root) / "evaluate.py"
    src = p if p.exists() and sha256_file(p) == DATASET_FILES["evaluate.py"] else Path(__file__).resolve().parent / "_evaluate.py"
    spec = importlib.util.spec_from_file_location("viosce_evaluate", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, ("snapshot evaluate.py" if src == p else "kit copy of evaluate.py (identical sha256)")


def last_episodes(path: Path) -> dict:
    out = {}
    if Path(path).exists():
        for e in read_jsonl(path):
            out[e["profile_id"]] = e
    return out


def predictions(episodes: dict) -> list[dict]:
    return [{"profile_id": pid, "ranking": e["ranking"], "n_questions": e["n_questions"]}
            for pid, e in sorted(episodes.items()) if e.get("status") == "ok"]


def write_predictions(preds: list[dict], path: Path) -> Path:
    Path(path).write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in preds), encoding="utf-8")
    return Path(path)


def evaluate_subset(ev, pred_path: Path, data_root: Path, ids: set | None) -> dict:
    """Run the official scorer; with ``ids`` restrict the case list (metadata) to those profiles — same code, smaller denominator."""
    if ids is None:
        return ev.evaluate(Path(pred_path), Path(data_root))
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "data").mkdir()
        (t / "profiles").mkdir()
        shutil.copy(Path(data_root) / "data" / "diseases.jsonl", t / "data" / "diseases.jsonl")
        meta = [m for m in read_jsonl(Path(data_root) / "profiles" / "dev_metadata.jsonl") if m["profile_id"] in ids]
        (t / "profiles" / "dev_metadata.jsonl").write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in meta), encoding="utf-8")
        keep = [json.loads(x) for x in Path(pred_path).read_text(encoding="utf-8").splitlines() if x.strip()]
        keep = [p for p in keep if p["profile_id"] in ids]
        sub = t / "pred.jsonl"
        write_predictions(keep, sub)
        return ev.evaluate(sub, t)


def score_run(run_dir: Path, data_root: Path) -> dict:
    run_dir = Path(run_dir)
    man = json.loads((run_dir / "run.json").read_text(encoding="utf-8")) if (run_dir / "run.json").exists() else {}
    eps = last_episodes(run_dir / "episodes.jsonl")
    ev, which = load_evaluate(data_root)
    preds = predictions(eps)
    pp = write_predictions(preds, run_dir / "predictions.jsonl")
    attempted = set(man.get("case_ids") or eps)
    errors = sorted(pid for pid, e in eps.items() if e.get("status") != "ok")
    full = ev.evaluate(pp, Path(data_root))
    sub = evaluate_subset(ev, pp, Path(data_root), attempted) if attempted and len(attempted) < full["n_cases"] else None
    lf = Path(data_root) / "profiles" / "lite_ids.txt"                       # ViOSCE-Lite: the attempted set equals the shipped 100 ids
    is_lite = bool(sub) and lf.exists() and attempted == set(lf.read_text(encoding="utf-8").split())
    ok = [e for e in eps.values() if e.get("status") == "ok"]
    turns = [t for e in ok for t in e.get("transcript") or [] if not t.get("preamble")]
    agg = collections.Counter()
    for e in ok:
        for k, v in ((e.get("usage") or {}).get("doctor") or {}).items():
            agg["doctor_" + k] += v or 0
        for k, v in ((e.get("usage") or {}).get("patient") or {}).items():
            agg["patient_" + k] += v or 0
    st = [e.get("doctor_stats") or {} for e in ok]
    written = sum(s.get("names_written", 0) for s in st)
    custom = list(man.get("custom_reasons") or [])
    if errors:
        custom.append(f"{len(errors)} infrastructure errors")
    missing = sorted(attempted - set(eps))
    gc = collections.Counter()
    for e in ok:
        for k, v in (e.get("guard_counts") or {}).items():
            gc[k] += v
    pg = man.get("patient_guard") or (man.get("config") or {}).get("patient_guard") or "off"
    rep = {"scorer": which, "track": man.get("track") or ("guarded (experimental)" if pg != "off" else "standard"), "patient_guard": pg,
           "official_score": not custom and not missing and not errors and sub is None,
           "custom_reasons": custom, "n_attempted": len(attempted), "n_ok": len(ok), "n_error": len(errors), "error_ids": errors[:50],
           "n_missing": len(missing), "itt_full_split": full, "attempted_cases": sub,
           "lite": sub if is_lite else None, "official_lite_score": bool(is_lite and not custom and not missing and not errors),
           "describe": {"mean_questions_ok": round(sum(e["n_questions"] for e in ok) / len(ok), 2) if ok else None,
                        "truncated_rate": round(sum(1 for e in ok if e.get("truncated")) / len(ok), 4) if ok else None,
                        "patient_fallback_rate_per_turn": round(sum(t.get("fallback", False) for t in turns) / len(turns), 4) if turns else None,
                        "names_written": written, "names_mapped": sum(s.get("names_mapped", 0) for s in st),
                        "name_map_rate": round(sum(s.get("names_mapped", 0) for s in st) / written, 4) if written else None,
                        "guard_actions": dict(collections.Counter((t.get("guard") or {}).get("action", "pass") for t in turns)),
                        "patient_guard_counts": dict(sorted(gc.items())),
                        "question_sources": dict(collections.Counter(("bank" if str(t.get("source", "")).startswith("bank:") else t.get("source") or "free")
                                                                     for t in turns)),
                        "tokens": dict(agg)},
           "manifest": {k: man.get(k) for k in ("kit_version", "simulator_version", "dataset_version", "config_hash", "track", "patient", "doctor")}}
    (run_dir / "scores.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return rep
