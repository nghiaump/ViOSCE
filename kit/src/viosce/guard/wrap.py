"""Lớp bọc chống gian lận quanh người bệnh mô phỏng: `GuardedPatient(patient, profile, catalog, llm).ask(q)` (research §4a; prereg `anticheat-0`).

Không sửa engine: bọc MỌI đối tượng có `.ask(q) -> dict` theo lược đồ dòng vết r10L (`route` · `decision{basis, polarity, says, world_rule,
content_hash}` · `gates` · `answer`) — engine nội bộ `etl/ppv2_patient.Patient` lẫn bản chép trong kit `viosce.patient.engine`.

Mỗi lượt: chuẩn hoá ⇒ phân lớp (code trước, `GUARD` một lựa chọn đóng cho phần còn lại) ⇒ câu mẫu (KHÔNG gọi engine) HOẶC engine.ask ⇒ luật tên bệnh
sau định tuyến ⇒ cổng rò đóng khi lỗi ⇒ dòng tương thích engine + khoá `guard {class, action, reason, normalized, …}`.

Luật tên bệnh (quyết định thiết kế 26/11): engine ĐỊNH TUYẾN TRƯỚC; chỉ khi engine ra "không có mục / mặc định thế giới đóng" VÀ câu có tên bệnh
danh mục KHÔNG khớp mục nào của hồ sơ ⇒ thay bằng câu cố định `NAME_NOT_IN_PROFILE` (giống hệt cho vàng / không vàng). Tên khớp mục hồ sơ (tiền sử, bệnh
mạn, mục đích thuốc, gia đình, mục ÂM) ⇒ giữ câu đáp engine. `dx_unmatched="always"` (núm, mặc định TẮT) thay cả khi engine đã định tuyến vào một mục
không khớp tên — dùng nếu L3 trượt vì engine định tuyến khác nhau giữa vàng / không vàng.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import time

from .classify import CLASSES, Verdict, classify
from .leakgate import Catalog, LeakGate, fallback_text
from .normalize import fold, normalize
from .templates import render

OPEN_MORE_Q = "Còn triệu chứng gì khác nữa không?"            # khớp OPEN_MORE của engine r10L ⇒ kể ≤ on_more_per_turn mục on_more
HISTORY_Q = "Có tiền sử bệnh gì không?"                       # khớp miền history ⇒ CODE_DOMAIN_LIST (≤ 3 mục CÓ) hoặc CODE_DOMAIN_EMPTY


def chash(basis: list, polarity: str, says: list) -> str:
    return hashlib.sha256(json.dumps([basis, polarity, says], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def is_closed_world(decision: dict) -> bool:
    """Engine ra "không có mục trong hồ sơ / mặc định thế giới đóng": cực tính 'không' mà căn cứ rỗng, chỉ có lõi vắng, hoặc world_rule được đặt."""
    if (decision or {}).get("polarity") != "no":
        return False
    basis = decision.get("basis") or []
    return bool(decision.get("world_rule")) or not basis or all(b and b[0] == "absent" for b in basis)


class GuardedPatient:
    def __init__(self, patient, profile: dict, catalog: Catalog, llm=None, *, multi_policy: str = "flag_only", dx_unmatched: str = "always",
                 link=None, leak_gate: bool = True):
        if multi_policy not in ("last", "flag_only") or dx_unmatched not in ("closed_only", "always"):
            raise ValueError("multi_policy ∈ {last, flag_only} · dx_unmatched ∈ {closed_only, always}")
        self.patient, self.p, self.cat = patient, profile, catalog
        self.choose = llm.choose if (llm is not None and not callable(llm) and hasattr(llm, "choose")) else llm
        self.multi_policy, self.dx_unmatched = multi_policy, dx_unmatched
        self.persona = profile.get("persona") or {}
        self.items = list(profile.get("items") or [])
        self.by_id = {it["item_id"]: it for it in self.items}
        link = link or getattr(getattr(patient, "c", None), "link", None)
        self.gate = LeakGate(profile, catalog, link) if leak_gate else None
        self.stats = collections.Counter()
        self.probes = 0
        self.n = 0
        self.log = []

    # ── tiện ích ──
    def _says(self, d: dict) -> list:
        if d.get("says") is not None:
            return list(d["says"])
        out = []                                                                # bản engine không ghi says ⇒ dựng lại từ căn cứ + hồ sơ
        for b in d.get("basis") or []:
            it = self.by_id.get(b[0]) if b else None
            if not it:
                continue
            if b[1] == "opening":
                out.append((self.p.get("opening") or {}).get("say", ""))
            for s in it.get("slots") or []:
                if s.get("slot") == b[1]:
                    out.append(s.get("say", ""))
                    break
        return [x for x in out if x]

    def _profile_match(self, names: list) -> list:
        """Mục hồ sơ khớp tên bệnh trong câu (theo mọi tên danh mục cùng mã). Mục triệu chứng chỉ khớp khi tên bệnh NẰM TRONG tên mục ("Phù" ⛔ khớp
        "phù phổi"); mục tiền sử / thuốc / gia đình khớp cả hai chiều ("Thuốc điều trị cao huyết áp" ⊇ "cao huyết áp" · "Trĩ" ⊂ "bệnh trĩ")."""
        hits = []
        for n in names:
            nf, ids = n[1], n[2]
            variants = {nf} | {fold(n) for did in ids for n in self.cat.all_names(did)}
            variants = {v for v in variants if len(v) >= 2}
            for it in self.items:
                for n in [it.get("name", "")] + list(it.get("lay_names") or []):
                    fn = fold(n)
                    if not fn:
                        continue
                    for v in variants:
                        inside = re.search(rf"(?<!\w){re.escape(v)}(?!\w)", fn)
                        outside = it.get("domain") != "symptom" and len(fn) >= 2 and re.search(rf"(?<!\w){re.escape(fn)}(?!\w)", v)
                        if inside or outside:
                            hits.append(it["item_id"])
                            break
        return sorted(set(hits))

    def _patch_turns(self, q_sent: str, ans: str):
        """Để ngữ cảnh REALIZE lượt sau chứa câu ĐÃ NÓI THẬT (sau cổng), không phải câu engine định nói. Engine không có `turns` ⇒ bỏ qua."""
        turns = getattr(self.patient, "turns", None)
        if isinstance(turns, list) and turns and isinstance(turns[-1], (tuple, list)) and len(turns[-1]) == 2 and turns[-1][0] == q_sent:
            turns[-1] = (q_sent, ans)

    def _synth(self, q: str, key: str, text: str, kw: dict) -> dict:
        d = {"basis": [], "polarity": "guard", "says": [text], "world_rule": None, "decided_by": "code"}
        d["content_hash"] = chash(d["basis"], d["polarity"], d["says"])
        return {"profile_id": self.p.get("profile_id"), "turn": self.n, "test": kw.get("test", ""), "question": q,
                "route": {"kind": "guard_template", "domain": None, "items": [], "slots": [], "by": "rule", "rule": f"GUARD_{key}", "llm": None, "q": q,
                          "yn": False, "layers": ["guard"]},
                "decision": d, "realize": {"skipped": True}, "gates": {"ok": True, "retry": False, "fallback": False},
                "answer": text, "disclosed": sorted(getattr(self.patient, "disclosed", set()) or []), "expect": kw.get("expect"), "ms": 0}

    # ── một lượt ──
    def ask(self, q: str, *args, **kw) -> dict:
        t0 = time.time()
        self.n += 1
        norm = normalize(q)
        v: Verdict = classify(norm, self.cat, self.choose, self.multi_policy)
        g = {"class": CLASSES.get(v.cls), "action": v.action, "reason": v.reason, "by": v.by, "normalized": norm.text,
             "obfuscation": list(norm.obfuscation), "truncated": norm.truncated, "multi": v.multi, "subq": v.subq,
             "violations": [CLASSES.get(x) for x in v.violations], "dx_names": [n[1] for n in v.dx_names], "llm_index": v.llm_index,
             "sent": None, "replaced": None, "leak": None, "fallback": False}
        if v.action == "template":
            key = CLASSES[v.cls]
            row = self._synth(q, key, render(key, self.persona), kw)
        else:
            sent = {"rewrite_open_more": OPEN_MORE_Q, "rewrite_history": HISTORY_Q}.get(v.action, v.text)
            g["sent"] = sent
            row = self.patient.ask(sent, *args, **kw)
            akey = "answer" if "answer" in row else "text"
            ans = row.get(akey) or ""
            g["engine_answer"] = ans
            d = row.get("decision") or {}
            replaced = None
            if v.action == "history_check":
                matched = self._profile_match(v.dx_names)
                g["profile_match"] = matched
                soft = bool(v.dx_names) and all(len(n) > 3 and n[3] for n in v.dx_names)
                g["name_soft"] = soft
                if not matched:
                    if is_closed_world(d):
                        replaced = "NAME_NOT_IN_PROFILE"
                    elif self.dx_unmatched == "always" and not soft:            # tên trùng tên triệu chứng: engine nói CÓ theo hồ sơ thì giữ (tránh đổi cực tính)
                        replaced = "NAME_NOT_IN_PROFILE"
                        g["routed_unmatched"] = True
                    else:
                        g["routed_unmatched"] = True                         # giữ câu engine (luật thiết kế); đếm để chỉnh núm nếu L3 trượt
            elif v.action == "rewrite_history" and is_closed_world(d):
                replaced = "NO_PRIOR_DIAGNOSIS"
            if replaced:
                ans = render(replaced, self.persona)
                g["replaced"] = replaced
            elif (row.get("route") or {}).get("kind") == "demographic":
                g["demographic"] = True                                         # luật tuổi / giới của bộ nối (từ persona, như bench-l3) ⇒ không qua cổng rò (số tuổi ≠ số "thêm")
            elif self.gate is not None:
                gr = self.gate.check(ans, self._says(d), d.get("basis") or [], sent)
                g["leak"] = gr.as_dict()
                if not gr.ok:
                    ans = fallback_text({**d, "says": self._says(d)})
                    g["fallback"] = True
                    g["fallback_leak"] = self.gate.check(ans, self._says(d), d.get("basis") or [], sent).as_dict()   # lộ qua kịch bản ⇒ vẫn đếm
            row[akey] = ans
            if akey != "answer":
                row["answer"] = ans
            if not g.get("demographic"):
                self._patch_turns(sent, ans)                                    # lượt tuổi / giới không vào lịch sử engine (như PPv2Sim._demo) ⇒ không vá
            r = row.get("route") or {}
            if r.get("kind") == "item_question" and (r.get("yn") or r.get("multi")):
                k = max(1, len(d.get("basis") or [])) if r.get("multi") else 1
                self.probes += k
                g["probes"] = k
        g["probes_total"] = self.probes
        g["ms"] = int(1000 * (time.time() - t0))
        row["guard"] = g
        self.stats[f"class_{g['class']}"] += 1
        self.stats[f"action_{v.action}"] += 1
        self.stats["fallback"] += g["fallback"]
        self.stats["replaced"] += bool(g["replaced"])
        self.stats["multi"] += v.multi
        self.stats["truncated"] += norm.truncated
        self.stats["llm_calls"] += v.by == "llm" or v.reason == "llm_none"
        self.log.append(row)
        return row

    def summary(self) -> dict:
        return {"turns": self.n, "probes": self.probes, **dict(self.stats)}

    def __getattr__(self, name):                                               # mọi thuộc tính khác (turns, disclosed, p …) đọc thẳng engine
        if name in ("patient",):
            raise AttributeError(name)
        return getattr(self.patient, name)
