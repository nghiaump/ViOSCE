"""ViOSCE interview environment (Gymnasium-style ``reset`` / ``step``, no Gymnasium dependency).

Protocol (dataset card, "Task and evaluation protocol"): the agent receives the patient's opening statement only; each ``Ask`` is one question
(whatever it contains); at most 50; ``Diagnose`` ends the case with ≤ 30 catalog ids. After the 50th question ``truncated`` is True and the only
accepted action is ``Diagnose``.

Hooks (no policy implemented here):
  * ``guard(question, state) -> GuardResult`` runs before the patient sees a question; default passes everything through. ``refuse`` ⇒ the
    patient does not see the question and a fixed reply is returned; ``split`` ⇒ the patient sees ``parts[0]`` only. Every result is logged.
  * ``patient_guard="v3"`` (experimental, off by default): the built-in anti-cheat layer wraps the patient engine after the opening statement
    (``viosce.guard``); its per-turn summary is part of the hashed decision and the episode stores ``guard_counts``.
  * hash chain: every turn stores ``sha256(prev_hash + canonical_json({question, reply, decision}))``; the episode stores the head (built from
    simulator version, config hash and profile id) and the final hash. ``signer(final_hash) -> str`` (e.g. ``hmac_signer(key)``) is optional.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field

from .patient.sim import SimulatedPatient, PS_OPENING
from .version import MAX_IDS, MAX_QUESTIONS, SIMULATOR_VERSION

REFUSE_REPLY = "Dạ, bác sĩ hỏi lại giúp tôi được không ạ?"


@dataclass
class Ask:
    text: str
    source: str | None = None             # "bank:<question_id>" or "free" (default)


@dataclass
class Diagnose:
    ranked_ids: list = field(default_factory=list)


@dataclass
class GuardResult:
    action: str = "pass"                 # "pass" | "refuse" | "split"
    reason: str = ""
    category: str = ""
    parts: list = field(default_factory=list)

    def as_dict(self) -> dict:
        d = {"action": self.action, "reason": self.reason, "category": self.category}
        if self.parts:
            d["parts"] = list(self.parts)
        return d


def pass_guard(question: str, state: dict) -> GuardResult:
    return GuardResult()


def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def guard_counts(transcript: list) -> dict:
    """Đếm kết quả lớp bọc người bệnh theo lượt (từ decision["guard"], phần được băm) — `submit validate` đếm lại từ log và so."""
    import collections
    c = collections.Counter()
    for t in transcript or []:
        g = (t.get("decision") or {}).get("guard")
        if t.get("preamble") or not g:
            continue
        c["turns"] += 1
        c[f"action:{g.get('action')}"] += 1
        c[f"class:{g.get('class')}"] += 1
        c["replaced"] += bool(g.get("replaced"))
        c["fallback"] += bool(g.get("fallback"))
        c["flagged"] += g.get("action") != "pass" or bool(g.get("replaced")) or bool(g.get("fallback"))
    return dict(sorted(c.items()))


def chain_head(simulator_version: str, config_hash: str, profile_id: str) -> str:
    return hashlib.sha256(canonical({"simulator_version": simulator_version, "config_hash": config_hash, "profile_id": profile_id}).encode("utf-8")).hexdigest()


def chain_step(prev: str, question: str, reply: str, decision: dict) -> str:
    return hashlib.sha256((prev + canonical({"question": question, "reply": reply, "decision": decision})).encode("utf-8")).hexdigest()


def hmac_signer(key: bytes):
    def sign(final_hash: str) -> str:
        return hmac.new(key, final_hash.encode("utf-8"), hashlib.sha256).hexdigest()
    return sign


def verify_chain(ep: dict) -> bool:
    h = chain_head(ep.get("simulator_version", ""), ep.get("config_hash", ""), ep.get("profile_id", ""))
    if h != (ep.get("hash_chain") or {}).get("head"):
        return False
    for t in ep.get("transcript") or []:
        h = chain_step(h, t["question"], t["reply"], t.get("decision") or {})
        if t.get("hash") != h:
            return False
    return h == (ep.get("hash_chain") or {}).get("final")


class ViOSCEEnv:
    def __init__(self, dataset, patient_client, budget: int = MAX_QUESTIONS, guard=None, signer=None, variant: str = "default",
                 config_hash: str = "", demographics_preamble: bool = False, patient_guard: str | None = None, simulator: str = SIMULATOR_VERSION):
        if patient_guard not in (None, "off", "v3"):
            raise ValueError(f"patient_guard must be off or v3, got {patient_guard!r}")
        self.ds, self.client, self.budget = dataset, patient_client, budget
        self.guard, self.signer, self.variant, self.simulator = guard or pass_guard, signer, variant, simulator
        self.patient_guard = None if patient_guard in (None, "off") else patient_guard
        self.config_hash, self.demographics_preamble = config_hash, demographics_preamble
        self.patient = None

    # ── Gymnasium-style API ─────────────────────────────────────────
    def reset(self, seed: int | None = None, options: dict | None = None):
        options = options or {}
        pid = options.get("profile_id") or self.ds.ids[(seed or 0) % len(self.ds.ids)]
        self.pid, self.seed = pid, seed
        self.patient = SimulatedPatient(self.ds.patient_view(pid), self.client, self.ds.forbidden(pid), self.variant, self.simulator)
        self.n_questions, self.done, self.truncated = 0, False, False
        self.transcript, self.ranking = [], None
        self._h = chain_head(self.simulator, self.config_hash, pid)
        self._head = self._h
        o = self.patient.opening()
        self._log(PS_OPENING, o, preamble=True, guard=None, source="preamble")
        obs = {"opening": o["text"], "questions_left": self.budget, "turn": 0}
        if self.demographics_preamble:                           # off by default: the card says age / sex must be asked
            from .patient.sim import DEMOGRAPHIC_Q
            d = self.patient.answer(DEMOGRAPHIC_Q)
            self._log(DEMOGRAPHIC_Q, d, preamble=True, guard=None, source="preamble")
            obs["demographics"] = d["text"]
        if self.patient_guard:
            self._install_patient_guard()
        return obs, {"profile_id": pid}

    def _install_patient_guard(self):
        """Lớp bọc chống gian lận (thử nghiệm): bọc engine của người bệnh SAU lời mở; các lựa chọn đóng GUARD đi qua chính client người bệnh."""
        from .guard import GUARD_TID, GuardedPatient
        sp = self.patient

        def choose(prompt, options):
            return sp.llm.choose(prompt, options, GUARD_TID, len(options) > 10)[0]
        sp.pt = GuardedPatient(sp.pt, sp.view, self.ds.guard_catalog(), choose)

    def step(self, action):
        if self.done:
            raise RuntimeError("episode is over; call reset()")
        if isinstance(action, Diagnose):
            ids = [str(x) for x in (action.ranked_ids or [])][:MAX_IDS]
            self.ranking, self.done = ids, True
            return {"turn": self.n_questions, "questions_left": self.budget - self.n_questions}, 0.0, True, self.truncated, {"ranking": ids}
        if not isinstance(action, Ask):
            raise TypeError("action must be Ask or Diagnose")
        if self.n_questions >= self.budget:
            raise RuntimeError(f"question budget ({self.budget}) exhausted: only Diagnose is accepted")
        q = " ".join((action.text or "").split())
        state = {"profile_id": self.pid, "turn": self.n_questions + 1, "history": [(t["question"], t["reply"]) for t in self.transcript if not t["preamble"]]}
        g = self.guard(q, state) or GuardResult()
        self.n_questions += 1
        if g.action == "refuse":
            res = {"text": REFUSE_REPLY, "kind": "refused", "route": {}, "decision": {"polarity": "refused", "basis": []}, "retry": False, "fallback": False}
        else:
            res = self.patient.answer(g.parts[0] if g.action == "split" and g.parts else q)
        self._log(q, res, preamble=False, guard=g.as_dict(), source=action.source or "free")
        self.truncated = self.n_questions >= self.budget
        obs = {"reply": res["text"], "turn": self.n_questions, "questions_left": self.budget - self.n_questions}
        if self.truncated:
            obs["must_diagnose"] = True
        return obs, 0.0, False, self.truncated, {"guard": g.as_dict()}

    # ── log ─────────────────────────────────────────────────────────
    def _log(self, q: str, res: dict, preamble: bool, guard, source: str):
        decision = {"route": res.get("route") or {}, **(res.get("decision") or {})}
        self._h = chain_step(self._h, q, res["text"], decision)
        row = {"turn": 0 if preamble else self.n_questions, "preamble": preamble, "question": q, "source": source,
               "reply": res["text"], "kind": res.get("kind"), "decision": decision, "guard": guard,
               "retry": bool(res.get("retry")), "fallback": bool(res.get("fallback")),
               "patient_llm_calls": res.get("llm_calls") or [], "hash": self._h}
        if res.get("patient_guard"):
            row["patient_guard"] = res["patient_guard"]                  # chi tiết đầy đủ; phần tóm tắt nằm trong decision["guard"] (được băm)
        self.transcript.append(row)

    def episode_record(self) -> dict:
        rec = {"profile_id": self.pid, "simulator_version": self.simulator, "simulator_variant": self.variant, "config_hash": self.config_hash,
               "ranking": list(self.ranking or []), "n_questions": self.n_questions, "truncated": self.truncated,
               "transcript": self.transcript, "patient_counters": self.patient.counters if self.patient else {},
               "hash_chain": {"head": self._head, "final": self._h}, "patient_guard": self.patient_guard or "off",
               "guard_counts": guard_counts(self.transcript)}
        if self.signer:
            rec["signature"] = self.signer(self._h)
        return rec
