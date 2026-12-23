"""Simulator fidelity check (prereg `evalkit-0` gate A): replay frozen doctor question sequences through the kit's patient and compare the per-turn
DECISIONS with the maintainers' internal simulator run on the same questions, same server, same time.

Replay input (JSONL, one line per conversation): ``{"profile_id": …, "family": …, "questions": [q1, q2, …]}`` — questions in the exact order the
patient received them (the first one is normally the opening question). The patient is stateful (items already disclosed, previous turns), so a
conversation is replayed in order by one patient object.

Per-turn output (identical schema for the kit and the internal reference):
    {"profile_id", "family", "turn", "q", "kind",
     "route": {"kind", "domain", "items", "slots", "rule", "by", "layers", "multi", "absent", "llm"},
     "decision": {"polarity", "basis", "polarity_by", "decided_by", "world_rule", "content_hash"},
     "answer", "retry", "fallback", "error"}
Gate unit: decision = (route.items, route.slots, route.by) + decision.polarity + decision.basis. Reply text equality is descriptive only.
"""
from __future__ import annotations

import collections
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .data import read_jsonl
from .env import canonical
from .llm import InfraError
from .patient.sim import SimulatedPatient
from .version import SIMULATOR_VERSION

GATE = 0.99


def turn_row(pid: str, family: str, turn: int, q: str, res: dict | None, error: str | None = None) -> dict:
    res = res or {}
    r, d = res.get("route") or {}, res.get("decision") or {}
    return {"profile_id": pid, "family": family, "turn": turn, "q": q, "kind": res.get("kind"),
            "route": {k: r.get(k) for k in ("kind", "domain", "items", "slots", "rule", "by", "layers", "multi", "absent", "llm")},
            "decision": {k: d.get(k) for k in ("polarity", "basis", "polarity_by", "decided_by", "world_rule", "content_hash")},
            "answer": res.get("text"), "retry": res.get("retry"), "fallback": res.get("fallback"), "error": error}


def decision_key(row: dict) -> str:
    r, d = row.get("route") or {}, row.get("decision") or {}
    return canonical([r.get("items"), r.get("slots"), r.get("by"), d.get("polarity"), d.get("basis")])


def replay(replay_path: str, ds, client, out_path: str, variant: str = "default", concurrency: int = 4, simulator: str | None = None) -> dict:
    convs = read_jsonl(Path(replay_path))
    lock, rows = threading.Lock(), []
    # Resume: each finished conversation is appended to <out>.partial as one line {"idx", "rows"}; a rerun skips conversations already there
    # without an infra error. Output file and its order are unchanged.
    part = Path(str(out_path) + ".partial")
    done = {}
    if part.exists():
        for line in part.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                if e.get("n") == len(convs) and not any(r.get("error") for r in e["rows"]):
                    done[e["idx"]] = e["rows"]
    for r in done.values():
        rows.extend(r)
    fp = part.open("a", encoding="utf-8")

    def one(ic):
        i0, c = ic
        if i0 in done:
            return
        pid, fam = c["profile_id"], c.get("family", "")
        sp = SimulatedPatient(ds.patient_view(pid), client.child(), ds.forbidden(pid), variant, **({"simulator": simulator} if simulator else {}))
        out = []
        for i, q in enumerate(c["questions"], 1):
            try:
                out.append(turn_row(pid, fam, i, " ".join(q.split()), sp.answer(q)))
            except InfraError as e:
                out.append(turn_row(pid, fam, i, q, None, f"infra: {e}"[:300]))
                break
        with lock:
            rows.extend(out)
            fp.write(json.dumps({"idx": i0, "n": len(convs), "rows": out}, ensure_ascii=False) + "\n")
            fp.flush()

    with ThreadPoolExecutor(max(1, concurrency)) as ex:
        list(ex.map(one, enumerate(convs)))
    fp.close()
    rows.sort(key=lambda r: (r["family"], r["profile_id"], r["turn"]))
    Path(out_path).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"conversations": len(convs), "turns": len(rows), "errors": sum(1 for r in rows if r["error"]), "out": str(out_path), "simulator": simulator or SIMULATOR_VERSION}


def diff(ref_path: str, kit_path: str, show: int = 20) -> dict:
    ref = {(r["family"], r["profile_id"], r["turn"]): r for r in read_jsonl(Path(ref_path))}
    kit = {(r["family"], r["profile_id"], r["turn"]): r for r in read_jsonl(Path(kit_path))}
    fams = collections.defaultdict(collections.Counter)
    bad = []
    for k in sorted(set(ref) | set(kit)):
        c = fams[k[0]]
        a, b = ref.get(k), kit.get(k)
        c["turns"] += 1
        if a is None or b is None:
            c["missing_ref" if a is None else "missing_kit"] += 1
            continue
        if a.get("error") or b.get("error"):
            c["error"] += 1
            continue
        if a["q"] != b["q"]:
            c["question_mismatch"] += 1
        dm = decision_key(a) == decision_key(b)
        c["decision_match"] += dm
        c["answer_match"] += a.get("answer") == b.get("answer")
        for part, x, y in (("items", a["route"].get("items"), b["route"].get("items")), ("slots", a["route"].get("slots"), b["route"].get("slots")),
                           ("by", a["route"].get("by"), b["route"].get("by")), ("polarity", a["decision"].get("polarity"), b["decision"].get("polarity")),
                           ("basis", a["decision"].get("basis"), b["decision"].get("basis"))):
            c[f"match_{part}"] += x == y
        if not dm and len(bad) < show:
            bad.append({"key": list(k), "q": a["q"], "ref": {"route": a["route"], "decision": a["decision"]}, "kit": {"route": b["route"], "decision": b["decision"]}})
    out = {}
    for f, c in sorted(fams.items()):
        n = c["turns"]
        out[f] = {**dict(c), "decision_match_rate": round(c["decision_match"] / n, 4) if n else None,
                  "answer_match_rate": round(c["answer_match"] / n, 4) if n else None, "gate": GATE,
                  "pass": bool(n) and c["decision_match"] / n >= GATE}
    return {"families": out, "pass_all": bool(out) and all(v["pass"] for v in out.values()), "first_mismatches": bad}
