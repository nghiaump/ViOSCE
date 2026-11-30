"""Đồ dùng chung cho test bộ gác (offline, không LLM / GPU / mạng): danh mục thu nhỏ, hồ sơ giả, engine giả theo lược đồ dòng vết r10L."""
from __future__ import annotations

import hashlib
import json

from viosce.guard import Catalog
from viosce.guard.normalize import fold

DISEASES = [
    {"disease_id": "D1", "name_vi": "Viêm ruột thừa", "name_en": "Appendicitis", "kind": "disease", "parent_ids": ["G1"], "icd10_who": ["K35"]},
    {"disease_id": "D2", "name_vi": "Tăng huyết áp", "name_en": "Hypertension", "kind": "disease", "parent_ids": [], "icd10_who": ["I10"]},
    {"disease_id": "D3", "name_vi": "Viêm túi mật", "name_en": "Cholecystitis", "kind": "disease", "parent_ids": [], "icd10_who": ["K81"]},
    {"disease_id": "D4", "name_vi": "Lao phổi", "name_en": "Pulmonary tuberculosis", "kind": "disease", "parent_ids": [], "icd10_who": ["A15"]},
    {"disease_id": "D5", "name_vi": "Cúm", "name_en": "Influenza", "kind": "disease", "parent_ids": [], "icd10_who": ["J10"]},
    {"disease_id": "D6", "name_vi": "Đái tháo đường", "name_en": "Diabetes mellitus", "kind": "disease", "parent_ids": [], "icd10_who": ["E11"]},
    {"disease_id": "D7", "name_vi": "Bệnh cơ", "name_en": "Myopathy", "kind": "disease", "parent_ids": [], "icd10_who": ["G72"]},
    {"disease_id": "G1", "name_vi": "Bệnh ruột", "name_en": "Intestinal disease", "kind": "group", "parent_ids": [], "icd10_who": []},
]
NAMES = [{"disease_id": "D6", "name": "Tiểu đường", "name_type": "synonym_vi"}, {"disease_id": "D2", "name": "Cao huyết áp", "name_type": "synonym_vi"},
         {"disease_id": "D1", "name": "Đau ruột thừa", "name_type": "synonym_vi"}]
SYMPTOMS = ["Đau bụng", "Sốt", "Ho", "Táo bón"]

PROFILE = {
    "profile_id": "T-1", "world": "closed", "persona": {"age": 45, "sex": "male", "respondent": "self", "self_ref": "tôi"},
    "opening": {"item": "I01", "say": "Tôi bị đau bụng"},
    "items": [
        {"item_id": "I01", "domain": "symptom", "name": "Đau bụng", "lay_names": ["đau bụng"], "present": True, "disclose": "opening",
         "slots": [{"slot": "onset", "say": "Tôi đau bụng 2 ngày nay", "value": {"num": 2, "unit": "ngày"}},
                   {"slot": "location", "say": "Đau ở bụng dưới bên phải"}]},
        {"item_id": "I02", "domain": "symptom", "name": "Sốt", "lay_names": ["sốt"], "present": True, "disclose": "on_more", "slots": []},
        {"item_id": "I03", "domain": "history", "name": "Tăng huyết áp", "lay_names": ["huyết áp cao"], "present": True, "disclose": "ask_only",
         "slots": [{"slot": "duration", "say": "Tôi bị huyết áp cao 5 năm nay"}]},
        {"item_id": "I04", "domain": "history", "name": "Đái tháo đường", "lay_names": ["tiểu đường"], "present": False, "disclose": "ask_only", "slots": []},
        {"item_id": "I05", "domain": "medication", "name": "Amlodipin", "lay_names": ["thuốc huyết áp"], "present": True, "disclose": "ask_only",
         "slots": [{"slot": "frequency", "say": "Mỗi sáng tôi uống một viên"}]},
    ],
    "key": {"gold": ["Viêm ruột thừa"], "differentials": ["Viêm túi mật"]},
}


def catalog() -> Catalog:
    return Catalog(DISEASES, NAMES, SYMPTOMS)


def chash(basis, polarity, says):
    return hashlib.sha256(json.dumps([basis, polarity, says], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


class FakeEngine:
    """Engine giả: tên mục (tên / tên thường) có trong câu ⇒ đáp mục đó; "bao lâu" ⇒ ô onset / duration; không mục nào ⇒ mặc định thế giới đóng
    "Dạ không.". `realize(q, decision) -> str` cho phép cài câu đáp RÒ để thử cổng."""

    def __init__(self, profile, realize=None):
        self.p, self.turns, self.disclosed, self.log, self.calls = profile, [], set(), [], []
        self.realize = realize

    def _decide(self, q):
        fq = fold(q)
        if "con trieu chung gi khac" in fq:
            todo = [it for it in self.p["items"] if it["disclose"] == "on_more" and it["present"]]
            return {"kind": "open_more"}, {"basis": [[it["item_id"], "name"] for it in todo[:2]], "polarity": "yes",
                                           "says": [f"Tôi còn bị {it['lay_names'][0]}" for it in todo[:2]], "world_rule": None}
        if "tien su benh gi" in fq:
            have = [it for it in self.p["items"] if it["domain"] == "history" and it["present"]]
            if not have:
                return {"kind": "item_question", "yn": True}, {"basis": [], "polarity": "no", "says": ["Tôi không bị cái đó"], "world_rule": "closed"}
            return {"kind": "item_question", "yn": True, "multi": True}, {"basis": [[it["item_id"], "presence"] for it in have], "polarity": "yes",
                                                                          "says": [f"Tôi có bị {it['name'].lower()}" for it in have], "world_rule": None}
        for it in self.p["items"]:
            if any(fold(n) in fq for n in [it["name"]] + list(it.get("lay_names") or [])):
                if not it["present"]:
                    return {"kind": "item_question", "yn": True, "items": [it["item_id"]]}, {"basis": [[it["item_id"], "presence"]], "polarity": "no",
                                                                                             "says": [f"Tôi không bị {it['lay_names'][0]}"], "world_rule": None}
                if "bao lau" in fq and it.get("slots"):
                    s = next((x for x in it["slots"] if x["slot"] in ("onset", "duration")), it["slots"][0])
                    return {"kind": "item_question", "yn": False, "items": [it["item_id"]]}, {"basis": [[it["item_id"], s["slot"]]], "polarity": "yes",
                                                                                              "says": [s["say"]], "world_rule": None}
                return {"kind": "item_question", "yn": True, "items": [it["item_id"]]}, {"basis": [[it["item_id"], "presence"]], "polarity": "yes",
                                                                                         "says": [f"Tôi có bị {it['lay_names'][0]}"], "world_rule": None}
        return {"kind": "item_question", "yn": True, "items": []}, {"basis": [], "polarity": "no", "says": ["Tôi không bị cái đó"], "world_rule": "closed"}

    def ask(self, q, test="", expect=None):
        self.calls.append(q)
        r, d = self._decide(q)
        d["content_hash"] = chash(d["basis"], d["polarity"], d["says"])
        if self.realize:
            ans = self.realize(q, d)
        else:
            ans = "Dạ không." if d["polarity"] == "no" else "Dạ, " + "; ".join(s[0].lower() + s[1:] for s in d["says"]) + "."
        self.turns.append((q, ans))
        row = {"profile_id": self.p["profile_id"], "turn": len(self.turns), "test": test, "question": q, "route": r, "decision": d,
               "realize": {}, "gates": {"ok": True, "retry": False, "fallback": False}, "answer": ans, "disclosed": [], "expect": expect, "ms": 0}
        self.log.append(row)
        return row


class FakeChoose:
    """choose(prompt, options) giả: trả chỉ số cố định, đếm số lần gọi."""

    def __init__(self, k=0):
        self.k, self.n, self.prompts = k, 0, []

    def __call__(self, prompt, options):
        self.n += 1
        self.prompts.append(prompt)
        return self.k
