"""The ViOSCE patient as one object: profile view (no gold) + engine + the thin benchmark layer used in the maintainers' runs.

Benchmark layer (copied from the maintainers' bridge, same behaviour):
  * the opening question is ``PS_OPENING``;
  * an age / sex question that names no profile item is answered deterministically from the persona (the engine has no such rule);
  * questions are whitespace-normalised before routing.
Each answer returns the reply text plus the patient-side decision (route, polarity, basis ids) for logging and fidelity checks.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

from ..version import SIMULATOR_VERSION
from . import engine as E
from . import text as T

PS_OPENING = "Hôm nay đến khám vì vấn đề gì?"
DEMOGRAPHIC_Q = "Cho tôi xin tuổi và giới tính để ghi vào hồ sơ?"
DEMO_RX = re.compile(r"((bao nhiêu|mấy)\s+tuổi|tuổi\s*(và|,)\s*giới|giới tính|năm sinh|sinh năm)", re.I)
PATIENT_KEYS = ("profile_id", "schema", "split", "world", "persona", "opening", "items")
DATA_DIR = Path(__file__).resolve().parent / "data"


#: Simulator versions whose engine is a layer on another version's data tables (same linker / cores / synonyms; the layer changes code only).
DATA_OF = {"cert-1": "r10L-2", "cert-2": "r10L-2"}


@lru_cache(maxsize=4)
def sim_data(version: str = SIMULATOR_VERSION) -> dict:
    return json.loads((DATA_DIR / f"sim_{DATA_OF.get(version, version)}.json").read_text(encoding="utf-8"))


_CTX: dict = {}


def context(variant: str = "default", version: str = SIMULATOR_VERSION) -> E.Ctx:
    k = (version, variant)
    if k not in _CTX:
        _CTX[k] = E.Ctx(sim_data(version), variant)
    return _CTX[k]


_PC: dict = {}


def patient_class(variant: str = "default", version: str = SIMULATOR_VERSION):
    """Engine class for a simulator version: r10L-* ⇒ `engine.Patient`; cert-1 ⇒ the certified layer (`cert.patient_class`: r10L-3 + closed answers
    written by code, the LLM only chooses from closed lists); cert-2 ⇒ cert-1 + the ledger layer (questions about medicines, family history and
    allergies are recognised and answered by code, no LLM call)."""
    if version not in ("cert-1", "cert-2"):
        return E.Patient
    k = (version, variant)
    if k not in _PC:
        from . import cert, cert2
        layer = cert2 if version == "cert-2" else cert
        _PC[k] = layer.patient_class(E, cert.build_near(context(variant, version)), cert.PARTS_C9)
    return _PC[k]


def patient_view(profile: dict) -> dict:
    """What the patient may see: persona / opening / items. `key` (gold, differentials, hpi, bank answers …) and the canary are dropped; explicit
    `missing` slots are dropped too (simulator r10L reads every slot's `say` as a recorded statement; an absent slot follows the 'not noticed' path)."""
    out = {k: profile[k] for k in PATIENT_KEYS if k in profile}
    if any(sl.get("missing") for it in out.get("items") or [] for sl in it.get("slots") or []):
        out["items"] = [{**it, "slots": [sl for sl in it.get("slots") or [] if not sl.get("missing")]} for it in out["items"]]
    return out


def forbidden_phrases(gold_names: list[str], profile_id: str) -> list:
    """Gold disease name(s) ⇒ hashed phrases for the 'never name the diagnosis' gate (names of ≥ 2 syllables, as in the original)."""
    salt = f"viosce-forbidden|{profile_id}|"
    return [T.HashedPhrase.make(n, salt) for n in gold_names if n and len(n.split()) >= 2]


class PatientLLM:
    """Adapter from a role client to the engine's interface: ``call(prompt, tid) -> (text, sha)`` and ``choose(prompt, opts, tid, pad) -> (index, sha)``.
    Labels are ``str(i)`` or zero-padded (``pad``) exactly as the original; an out-of-list answer ⇒ None (counted by the client)."""

    def __init__(self, client):
        self.client = client
        self.calls: list = []

    def call(self, prompt: str, tid: str):
        try:
            out = self.client.complete(prompt, max_tokens=E.LIMITS["realize_max_tokens"], strip_think=False)
        except Exception as e:                                   # 4xx from the server (e.g. prompt too long) ⇒ no reply, like the original client
            if _is_bad_request(e):
                self.client._count(dropped=1)
                out = None
            else:
                raise
        sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
        self.calls.append({"tid": tid, "call": sha, "kind": "generate"})
        return out, sha

    def choose(self, prompt: str, opts: list, tid: str, pad: bool):
        w = len(str(len(opts) - 1)) if pad else 0
        labels = [f"{i:0{w}d}" if pad else str(i) for i in range(len(opts))]
        try:
            got = self.client.choose(prompt, labels, max_tokens=E.LIMITS["choose_max_tokens"])
        except Exception as e:
            if _is_bad_request(e):
                self.client._count(dropped=1)
                got = None
            else:
                raise
        sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
        k = int(got) if got is not None and got in labels else None
        self.calls.append({"tid": tid, "call": sha, "kind": "choose", "index": k})
        return k, sha


def _is_bad_request(e: Exception) -> bool:
    try:
        import openai
        return isinstance(e, openai.BadRequestError)
    except ImportError:  # pragma: no cover
        return False


def route_record(r: dict) -> dict:
    llm = []
    if r.get("llm_slot"):
        llm.append(["slot", r["llm_slot"].get("index")])
    if r.get("llm"):
        llm.append([r["llm"].get("step"), r["llm"].get("index")])
    return {"kind": r.get("kind"), "domain": r.get("domain"), "items": list(r.get("items") or []), "slots": list(r.get("slots") or []),
            "rule": r.get("rule"), "by": r.get("by"), "layers": list(r.get("layers") or []), "multi": bool(r.get("multi")),
            "absent": list(r.get("absent") or []), "llm": llm}


def decision_record(d: dict) -> dict:
    return {"polarity": d.get("polarity"), "basis": [list(b) for b in d.get("basis") or []], "polarity_by": d.get("polarity_by"),
            "decided_by": d.get("decided_by"), "world_rule": d.get("world_rule"), "content_hash": d.get("content_hash")}


def guard_record(g: dict) -> dict:
    """Tóm tắt kết quả lớp bọc một lượt (phần ghi vào decision, được băm): lớp · hành động · lý do · câu cố định thay thế · đường lùi · vi phạm."""
    return {"class": g.get("class"), "action": g.get("action"), "reason": g.get("reason"), "by": g.get("by"), "replaced": g.get("replaced"),
            "fallback": bool(g.get("fallback")), "multi": bool(g.get("multi")), "violations": list(g.get("violations") or [])}


class SimulatedPatient:
    def __init__(self, profile_view: dict, llm_client, forbidden: list | None = None, variant: str = "default", simulator: str = SIMULATOR_VERSION):
        assert "key" not in profile_view, "the patient must not receive the gold key"
        self.view = profile_view
        self.llm = PatientLLM(llm_client)
        self.pt = patient_class(variant, simulator)(profile_view, context(variant, simulator), self.llm, log=[], forbidden=forbidden or [])
        self.table = {it["item_id"]: it for it in profile_view["items"]}
        self.present = {i for i, it in self.table.items() if it.get("present")}
        self.disclosed: set = set()
        self.c = {k: 0 for k in ("turns", "routed_item", "fallback", "retry", "closed_world_no", "item_no", "clarify", "cannot_know", "open_more",
                                 "demo_rule", "llm_decided", "empty_reply")}

    @property
    def counters(self) -> dict:
        return {**self.c, "items_present": len(self.present), "items_revealed": len(self.disclosed & self.present)}

    def _demo(self, q: str) -> dict:
        pe = self.view.get("persona") or {}
        sex = {"male": "nam", "female": "nữ"}.get(pe.get("sex") or "", "")
        age = f"{pe['age']} tuổi" if pe.get("age") else ""
        wants_sex = bool(re.search(r"giới|nam hay nữ", q, re.I))
        wants_age = bool(re.search(r"tuổi|năm sinh|sinh năm", q, re.I))
        val = ", ".join(x for x in ((age if wants_age else ""), (sex if wants_sex else "")) if x) or ", ".join(x for x in (age, sex) if x)
        self.c["demo_rule"] += 1
        text = f"Dạ, tôi {val}." if val else "Dạ, cái đó tôi không rõ."
        return {"q": q, "text": text, "kind": "demographic", "route": {"kind": "demographic", "items": [], "slots": [], "by": "rule", "rule": "DEMOGRAPHIC"},
                "decision": {"polarity": "value", "basis": [["persona", "age_sex"]], "decided_by": "code"}, "retry": False, "fallback": False}

    def _turn(self, q: str) -> dict:
        n0 = len(self.llm.calls)
        row = self.pt.ask(q, "bench")
        r, d, g = row["route"], row["decision"], row["gates"]
        c = self.c
        c["turns"] += 1
        c["routed_item"] += bool(r.get("items"))
        c["fallback"] += bool(g.get("fallback"))
        c["retry"] += bool(g.get("retry"))
        c["llm_decided"] += d.get("decided_by") == "llm"
        c["empty_reply"] += bool(g.get("empty")) and not g.get("fallback")
        k = r.get("kind")
        c["clarify"] += k == "clarify" or d.get("polarity") == "clarify"
        c["cannot_know"] += k == "patient_cannot_know"
        c["open_more"] += k == "open_more"
        if d.get("polarity") == "no":
            c["closed_world_no" if d.get("world_rule") else "item_no"] += 1
        ids = {b[0] for b in d.get("basis") or [] if b and b[0] in self.table}
        if d.get("polarity") == "yes" or d.get("cert") == "ledger2":              # the ledger layer reads whole items aloud (polarity "value")
            self.disclosed |= ids
        dec = decision_record(d)
        gd = row.get("guard")
        if gd:                                                   # lớp bọc chống gian lận (thử nghiệm, --guard v3): tóm tắt vào decision ⇒ nằm trong chuỗi băm
            dec["guard"] = guard_record(gd)
        return {"q": row["question"], "text": row["answer"], "kind": k or "item", "route": route_record(r), "decision": dec,
                "retry": bool(g.get("retry")), "fallback": bool(g.get("fallback")), "llm_calls": self.llm.calls[n0:], "patient_guard": gd}

    def opening(self) -> dict:
        return self._turn(PS_OPENING)

    def answer(self, question: str) -> dict:
        q = " ".join((question or "").split())
        if DEMO_RX.search(q) and not self.pt.mentions(q, T.fold(q)):
            return self._demo(q)
        return self._turn(q)
