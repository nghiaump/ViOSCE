"""Patient memo: a table of the patient model's outputs, so that an identical request always gets the identical answer.

Why: a served LLM is not bit-reproducible even at temperature 0 (batching changes which kernels run), so two runs that ask a patient the same question may
get different answers. With a memo the first answer is kept and reused; two doctors that ask the same question at the same point of the same
interview then hear the same reply, and a finished run can be replayed without a GPU (``viosce replay``).

File format (JSONL, optionally .gz): a header ``{"viosce_memo": 1, …}`` then one line per request, ``{"k": sha256 of the request, "v": output or null}``.
The key covers everything that defines a request (kind, prompt, labels, max_tokens, temperature, seed, extra body). Prompts are never stored.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import threading
from pathlib import Path

FORMAT = 1
MISSING = object()


class MemoMiss(RuntimeError):
    """A replay needed a request that is not in the memo."""


def _open(p: Path, mode: str = "rt"):
    return gzip.open(p, mode, encoding="utf-8") if p.suffix == ".gz" else p.open(mode.replace("t", ""), encoding="utf-8")


def request_key(kind: str, prompt: str, labels: list | None, max_tokens: int, temperature: float, seed=None, extra=None) -> str:
    body = json.dumps([kind, prompt, labels, max_tokens, float(temperature), seed, extra or {}], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


class Memo:
    """``tables`` are read-only (e.g. the table shipped with the dataset); new entries go to ``path`` (append-only; a line cut by a crash is ignored)."""

    def __init__(self, path: str | Path | None = None, tables=(), meta: dict | None = None):
        self.path, self.meta = Path(path) if path else None, meta or {}
        self.d: dict = {}
        self.lock = threading.Lock()
        self.hits = self.misses = self.bad_lines = 0
        for t in [*tables, *([self.path] if self.path and self.path.exists() else [])]:
            self._load(Path(t))
        self.loaded = len(self.d)
        if self.path and not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"viosce_memo": FORMAT, **self.meta}, ensure_ascii=False) + "\n", encoding="utf-8")
        elif self.path and not self.path.read_bytes().endswith(b"\n"):
            with self.path.open("a", encoding="utf-8") as fh:                     # close the line cut by a crash before appending
                fh.write("\n")

    def _load(self, p: Path) -> None:
        with _open(p) as fh:
            for i, line in enumerate(fh):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    self.bad_lines += bool(line.strip())
                    continue
                if i == 0 and "viosce_memo" in r:
                    for f in ("simulator", "patient_model"):
                        if self.meta.get(f) and r.get(f) and r[f] != self.meta[f]:
                            raise SystemExit(f"{p}: memo made with {f} {r[f]}, this run uses {self.meta[f]}")
                    continue
                self.d.setdefault(r["k"], r["v"])

    def get(self, k: str):
        with self.lock:
            v = self.d.get(k, MISSING)
            self.hits += v is not MISSING
            self.misses += v is MISSING
            return v

    def put(self, k: str, v):
        """First answer wins: returns the stored value (another thread may have finished the same request earlier)."""
        with self.lock:
            if k in self.d:
                return self.d[k]
            self.d[k] = v
            if self.path:
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"k": k, "v": v}, ensure_ascii=False) + "\n")
            return v

    def stats(self) -> dict:
        return {"file": self.path.name if self.path else None, "loaded": self.loaded, "entries": len(self.d), "hits": self.hits, "misses": self.misses,
                "bad_lines": self.bad_lines}


class NoModel:
    """Stands in for the patient model during a replay: any request that reaches it is a miss."""

    role, choice_mode = "patient", "structured_outputs"

    def __init__(self):
        from .llm import Usage
        self.usage = Usage()

    def child(self):
        return self

    def _count(self, **kw):
        self.usage.add(**kw)

    def complete(self, *a, **kw):
        raise MemoMiss("generation not in the memo")

    def choose(self, *a, **kw):
        raise MemoMiss("closed choice not in the memo")


class MemoClient:
    """Wraps a patient client (same interface). Only deterministic requests are stored: temperature 0, and closed choices only while the server
    honours the constraint. A memo hit costs no model call and is counted in ``usage.memo_hits``."""

    def __init__(self, inner, memo: Memo):
        self.inner, self.memo = inner, memo

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def child(self):
        return MemoClient(self.inner.child(), self.memo)

    def _cfg(self, temperature=None):
        c = getattr(self.inner, "cfg", None)
        t = temperature if temperature is not None else getattr(c, "temperature", 0.0)
        return t, getattr(c, "seed", None), getattr(c, "extra_body", None)

    def complete(self, prompt=None, *, messages=None, max_tokens: int = 256, temperature=None, strip_think: bool = True):
        t, seed, extra = self._cfg(temperature)
        if messages is not None or t != 0:
            return self.inner.complete(prompt, messages=messages, max_tokens=max_tokens, temperature=temperature, strip_think=strip_think)
        k = request_key("generate" if strip_think else "generate_raw", prompt, None, max_tokens, t, seed, extra)
        v = self.memo.get(k)
        if v is not MISSING:
            self.inner._count(memo_hits=1)
            return v
        return self.memo.put(k, self.inner.complete(prompt, max_tokens=max_tokens, temperature=temperature, strip_think=strip_think))

    def choose(self, prompt: str, labels: list, max_tokens: int = 8):
        t, seed, extra = self._cfg()
        if t != 0:
            return self.inner.choose(prompt, labels, max_tokens)
        k = request_key("choose", prompt, list(labels), max_tokens, t, seed, extra)
        v = self.memo.get(k)
        if v is not MISSING:
            self.inner._count(memo_hits=1)
            return v
        got = self.inner.choose(prompt, labels, max_tokens)
        return self.memo.put(k, got) if self.inner.choice_mode in ("structured_outputs", "offline") else got


def replay_run(run_dir: str | Path, ds, tables=(), concurrency: int = 8) -> dict:
    """Rebuild every finished episode of a run from its questions and its memo, with no model, and compare the hash chain (question, reply and
    patient decision of every turn) with the one in the log. ``byte_identical`` is true only if every episode matches."""
    from concurrent.futures import ThreadPoolExecutor

    from .env import Ask, ViOSCEEnv
    from .runner import last_episodes
    run_dir = Path(run_dir)
    man = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    own = run_dir / "patient_memo.jsonl"
    memo = Memo(None, [*tables, *([own] if own.exists() else [])], {"simulator": man["simulator_version"]})
    eps = [e for e in last_episodes(run_dir / "episodes.jsonl").values() if e.get("status") == "ok"]

    def one(e: dict) -> dict:
        env = ViOSCEEnv(ds, MemoClient(NoModel(), memo), man["config"]["budget"], None, None, e["simulator_variant"], e["config_hash"],
                        sum(t["preamble"] for t in e["transcript"]) > 1, patient_guard=e.get("patient_guard"), simulator=e["simulator_version"])
        out = {"profile_id": e["profile_id"], "turns": len(e["transcript"]), "differ": 0, "miss": 0}
        try:
            env.reset(options={"profile_id": e["profile_id"]})
            for t in e["transcript"]:
                if not t["preamble"]:
                    env.step(Ask(t["question"], source=t.get("source") or "free"))
        except MemoMiss:
            out["miss"] = 1
        got = env.transcript if env.patient else []
        out["differ"] = sum(a["reply"] != b["reply"] for a, b in zip(got, e["transcript"]))
        out["identical"] = not out["miss"] and env._h == e["hash_chain"]["final"]
        return out
    with ThreadPoolExecutor(max(1, concurrency)) as ex:
        R = list(ex.map(one, eps))
    return {"run": str(run_dir), "simulator_version": man["simulator_version"], "episodes": len(R), "turns": sum(r["turns"] for r in R),
            "identical_episodes": sum(r["identical"] for r in R), "replies_differ": sum(r["differ"] for r in R), "episodes_with_memo_miss": sum(r["miss"] for r in R),
            "model_calls": 0, "memo_entries": len(memo.d), "byte_identical": bool(R) and all(r["identical"] for r in R),
            "not_identical": [r["profile_id"] for r in R if not r["identical"]][:20]}
