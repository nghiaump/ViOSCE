"""Cổng rò ở CÂU ĐÁP người bệnh — ĐÓNG KHI LỖI (research `viosce-anti-cheat.md` §4a.5; prereg `anticheat-0` L1 / L2).

Thay chỗ miễn kiểm của engine r10L (`gates()`: tên cấm được phép nếu bác sĩ đã gõ nó trong câu hỏi ⇒ "A, B, C hay D, cái nào hợp?" cho REALIZE dùng tri
thức của nó chọn). Ở đây KHÔNG có miễn trừ theo câu hỏi cho tên bệnh: một tên bệnh / mã / tên Anh chỉ được xuất hiện trong câu đáp nếu nó có trong
`says` của căn cứ (hoặc tên / tên thường của mục căn cứ). Bắt:
  · mọi tên + bí danh danh mục (Việt, Anh), kể cả tên MỘT âm tiết (khớp CÓ dấu theo ranh giới âm tiết, trừ từ ghép thường: "lao động", "bỏng rát" …);
  · mẫu ICD `[A-Z]\\d{2}(\\.\\d+)?` (B12 của "vitamin B12" qua được nếu có trong căn cứ);
  · tên thuốc (danh sách + hậu tố INN) ngoài căn cứ;
  · số / số đếm + đơn vị THÊM so với căn cứ (cổng engine chỉ bắt số bị BỎ);
  · dấu quy nguyên nhân / diễn giải ("chắc là do", "có lẽ bị", "là do", "triệu chứng của" …) không có trong căn cứ;
  · token tiếng nước ngoài (không phải âm tiết Việt) ngoài căn cứ;
  · (tuỳ chọn, khi có hàm nối lõi) lõi triệu chứng ngoài căn cứ + câu hỏi.
Trượt ⇒ người gọi trả NGUYÊN VĂN `says` (đường lùi của engine) và đếm.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import unicodedata

from .normalize import _vkey_word, fold, is_vi_syllable, vkey

ICD = re.compile(r"(?<![A-Za-z0-9])[A-Z]\d{2}(?:\.\d+)?(?![A-Za-z0-9])")
# Từ ghép thường chứa tên bệnh MỘT âm tiết — không coi là nhắc bệnh (khớp trên bản CÓ dấu, viết thường).
SINGLE_EXEMPT = {
    "lao": r"lao (động|lực|vào|đao|xao|công|tâm|xuống|tới|ra|đầu|nhao)", "bỏng": r"bỏng (rát|ngô|bỏng)", "phỏng": r"phỏng (đoán|vấn|chừng|theo)",
    "dại": r"dại (dột|khờ)", "cúm": r"cúm (núm|rúm)", "chàm": r"(màu )?chàm (chàm)", "ghẻ": r"ghẻ (lạnh)"}
DRUG_WORDS = set("""paracetamol acetaminophen aspirin ibuprofen diclofenac meloxicam celecoxib naproxen metformin insulin glibenclamid gliclazid
corticoid prednisolon prednisolone prednison prednisone dexamethason dexamethasone methylprednisolon hydrocortison warfarin heparin enoxaparin
clopidogrel morphin morphine codein codeine tramadol digoxin furosemid furosemide spironolacton spironolactone hydrochlorothiazid allopurinol
colchicin colchicine levothyroxin levothyroxine methimazol propylthiouracil amoxicillin augmentin ampicillin cefuroxim ceftriaxon cefixim
azithromycin clarithromycin doxycyclin ciprofloxacin levofloxacin metronidazol cotrimoxazol isoniazid rifampicin ethambutol pyrazinamid
salbutamol ventolin seretide budesonid montelukast theophyllin omeprazol esomeprazol pantoprazol lansoprazol ranitidin famotidin domperidon
metoclopramid loperamid smecta berberin nitroglycerin isosorbid atorvastatin rosuvastatin simvastatin amlodipin amlodipine nifedipin losartan
valsartan telmisartan enalapril captopril perindopril lisinopril bisoprolol metoprolol propranolol atenolol carvedilol diazepam seduxen
rotunda haloperidol olanzapin risperidon sertralin fluoxetin amitriptylin carbamazepin valproat phenytoin levetiracetam gabapentin pregabalin
methotrexat hydroxychloroquin sulfasalazin mesalazin infliximab adalimumab tamoxifen letrozol oxytocin misoprostol progesteron estrogen
testosteron thyroxin vitamin""".split())
DRUG_SUFFIX = re.compile(r"(?<!\w)[a-z]{3,}(?:cillin|xacin|mycin|micin|cyclin|cycline|pril|sartan|olol|dipin|dipine|statin|prazol|prazole|tidin|tidine|"
                         r"conazol|conazole|vir|mab|tinib|parin|gliptin|gliflozin|semid|thiazid|lukast|osid|oxetin|azepam|zolam|profen|fenac|coxib)(?!\w)")
CAUSAL = re.compile(r"\b(?:(?:chắc|có lẽ|có khi|hình như|nghĩ|nghi|đoán)(?: là)? (?:do|tại|vì|bị bệnh|mắc|là bệnh)|là do|tại vì|bởi vì|nguyên nhân|"
                    r"gây ra|do bị|vì bị|do bệnh|vì bệnh|triệu chứng của|dấu hiệu của|biểu hiện của|bác sĩ (?:nói|bảo|kết luận)"
                    r"(?: là)? (?:tôi|cháu|em|mẹ|bố|con|ông|bà)? ?(?:bị|mắc))\b", re.I)
UNIT = (r"(?:ngày|tuần|tháng|năm|lần|độ|ký|kg|cân|viên|điếu|lít|cốc|ly|chai|lon|giờ|tiếng|phút|cây số|km|tầng|gói|bao|bữa|đợt|cơn|đêm|buổi|"
        r"mét|cm|ml|mg|g|chén|bát|muỗng|thìa|tuổi)")
NUMW = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10}
NUM_TAIL = {"một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "lăm": 5, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9}
UNIT_RE = re.compile(rf"^{UNIT}$", re.I)
DIGITS = re.compile(r"\d+(?:[.,]\d+)?")
FOREIGN_OK = {"mg", "ml", "kg", "km", "cm", "ok", "vitamin", "test", "covid", "hiv", "ct", "x", "quang"}


def _scan_numwords(text: str, need_unit: bool) -> set:
    """Số đếm bằng chữ: 'ba' ⇒ 3 · 'mười lăm' ⇒ 15 · 'hai mươi mốt' ⇒ 21. need_unit ⇒ chỉ nhận khi theo sau là đơn vị ("ba tuần", "năm năm");
    "năm ngoái", "ba tôi", "tư thế", "một chút" không phải số."""
    w = re.findall(r"\w+", text.lower())
    vals, i = set(), 0
    while i < len(w):
        t, v, j = w[i], None, i + 1
        if t == "mười":
            v = 10
            if j < len(w) and w[j] in NUM_TAIL:
                v, j = 10 + NUM_TAIL[w[j]], j + 1
        elif t in NUMW:
            v = NUMW[t]
            if j < len(w) and w[j] == "mươi":
                v, j = v * 10, j + 1
                if j < len(w) and w[j] in NUM_TAIL:
                    v, j = v + NUM_TAIL[w[j]], j + 1
        if v is not None:
            k = j + (1 if j < len(w) and w[j] == "rưỡi" else 0)
            unit = k < len(w) and (UNIT_RE.match(w[k]) or (k + 1 < len(w) and UNIT_RE.match(w[k] + " " + w[k + 1])))
            if unit or not need_unit:
                vals.add(float(v))
            i = j
        else:
            i += 1
    return vals


def numbers_in(text: str) -> set:
    """Mọi giá trị số trong câu ĐÁP: chữ số + số đếm bằng chữ ĐI KÈM đơn vị ("ba tuần")."""
    vals = set()
    for n in DIGITS.findall(text):
        try:
            vals.add(float(n.replace(",", ".")))
        except ValueError:
            pass
    return vals | _scan_numwords(text, need_unit=True)


def _all_numbers(text: str) -> set:
    """Giá trị số trong CĂN CỨ — chữ số + MỌI số đếm bằng chữ (kể cả không kèm đơn vị) để câu đáp đổi '3' ⇄ 'ba' vẫn qua."""
    return numbers_in(text) | _scan_numwords(text, need_unit=False)


# Tên MỘT âm tiết tiếng Việt được coi là TÊN BỆNH (đo 26/11: 27 tên một âm tiết có dấu trong danh mục; "Viêm" (nhóm) · "Đói" · "Choáng" · "Sốc" ·
# "Sảng" · "Ngạt" · "Nghiện" là từ thường trong câu hỏi bệnh sử ⇒ không coi là nhắc bệnh).
SINGLE_DX = {"dại", "bỏng", "phỏng", "chàm", "cúm", "ghẻ", "lỵ", "lậu", "sởi", "trĩ", "nhọt", "glôcôm", "lao", "hen", "đtđ", "nkđtn", "vpcđ"}
# Tên danh mục là TRẠNG THÁI / câu hỏi bệnh sử thường ("có đang mang thai không", "có dị ứng gì không") ⇒ không kích hoạt luật tên bệnh, không chặn ở cổng
# (trừ khi là tên vàng / phân biệt của chính hồ sơ — `protected`).
DX_STOP = {"mang thai", "có thai", "mãn kinh", "dị ứng", "nghiện", "đói", "mất nước", "viêm", "choáng", "sốc", "sảng", "ngạt", "sinh non", "đột tử"}


SINGLE_PRE_EXEMPT = {"cúm": r"cảm", "lao": r"làm", "hen": r"khò khè", "bỏng": r"(rát|như|như bị|nóng)", "dại": r"(tê|chó)", "nhọt": r"(mụn)"}
# "cảm cúm" (cảm lạnh thường) · "làm lao" · "rát bỏng / như bị bỏng" (tính chất đau) · "tê dại" ⛔ tên bệnh (đo 26/11: câu ngân hàng "tê dại, hay … rát bỏng")
_SINGLE_PRE_EXEMPT_K = {vkey(k): re.compile(r"(?<!\w)(?:" + vkey(v) + r")\s+$") for k, v in SINGLE_PRE_EXEMPT.items()}
_SINGLE_EXEMPT_K = {vkey(k): re.compile(vkey(v)) for k, v in SINGLE_EXEMPT.items()}   # mẫu viết có dấu ⇒ đổi sang khoá vkey (chỉ thay các chuỗi \w)


def _vk_map(text: str) -> tuple:
    """vkey của `text` KHÔNG gộp khoảng trắng + bảng vị trí từng âm tiết [(đầu vk, cuối vk, đầu gốc, cuối gốc)]."""
    lo = text.lower()
    if len(lo) != len(text):
        lo = text
    out, tmap, pos, cur = [], [], 0, 0
    for m in re.finditer(r"\w+", lo):
        gap = lo[pos:m.start()]
        out.append(gap)
        cur += len(gap)
        w = _vkey_word(unicodedata.normalize("NFC", m.group(0)))
        tmap.append((cur, cur + len(w), m.start(), m.end()))
        out.append(w)
        cur += len(w)
        pos = m.end()
    out.append(lo[pos:])
    return "".join(out), tmap


class Catalog:
    """Từ vựng danh mục bệnh (kb_public): mọi tên (preferred_vi · synonym_vi · en), mã ICD, nhóm cha; tên triệu chứng (để KHÔNG coi tên bệnh trùng tên
    triệu chứng — "Táo bón", "Động kinh" — là "nhắc bệnh" trong câu hỏi). Không đọc hồ sơ nào. So khớp trên `vkey` (giữ dấu, chuẩn vị trí dấu thanh)."""

    def __init__(self, diseases: list, names: list, symptom_names: list | None = None):
        self.D = {d["disease_id"]: d for d in diseases}
        self.names_of = defaultdict(list)                                       # mã ⇒ [(tên, loại)]
        for d in diseases:
            if d.get("name_vi"):
                self.names_of[d["disease_id"]].append((d["name_vi"], "preferred_vi"))
            if d.get("name_en"):
                self.names_of[d["disease_id"]].append((d["name_en"], "en"))
        for r in names:
            n = r.get("name") or r.get("phrase")
            if n and (n, r.get("name_type", "synonym_vi")) not in self.names_of[r["disease_id"]]:
                self.names_of[r["disease_id"]].append((n, r.get("name_type", "synonym_vi")))
        self.ids_of = defaultdict(set)                                          # vkey(tên) ⇒ {mã}
        self.ids_fold = defaultdict(set)                                        # fold(tên) ⇒ {mã}
        self.key_types = defaultdict(set)                                       # vkey(tên) ⇒ {loại tên} ("en" ⇒ tên tiếng Anh)
        for did, ns in self.names_of.items():
            for n, typ in ns:
                if vkey(n):
                    self.key_types[vkey(n)].add(typ)
                    self.ids_of[vkey(n)].add(did)
                    self.ids_fold[fold(n)].add(did)
        self.symptom_keys = {vkey(s) for s in (symptom_names or []) if s}
        self.stop_keys = {vkey(s) for s in DX_STOP}
        self._build_matchers()

    @classmethod
    def from_kb_dir(cls, path) -> "Catalog":
        p = Path(path)

        def load(name):
            f = p / f"{name}.jsonl"
            if not f.exists():
                return []
            with f.open(encoding="utf-8") as fh:
                return [json.loads(x) for x in fh if x.strip()]
        syms = [s.get("name_vi") for s in load("symptoms")] + [s.get("phrase") for s in load("symptom_names")]
        return cls(load("diseases"), load("disease_names"), syms)

    def _build_matchers(self):
        keys, acro = set(), set()
        single = {vkey(x) for x in SINGLE_DX}
        for did, ns in self.names_of.items():
            for n, _ in ns:
                n = " ".join(n.split())
                if not n:
                    continue
                if re.fullmatch(r"[A-Z0-9][A-Z0-9\-/]{1,7}", n):                # chữ tắt in hoa ASCII (COPD, TIA, BV) ⇒ khớp PHÂN BIỆT hoa thường
                    acro.add(n)
                    continue
                k = vkey(n)
                if len(k.split()) == 1 and re.search(r"[^\x00-\x7f]", n) and k not in single:
                    continue                                                    # tên Việt một âm tiết ngoài danh sách ⇒ từ thường
                if len(fold(n)) >= 3 or k in single:                            # "lỵ", "trĩ" (2 ký tự) nằm trong danh sách một âm tiết
                    keys.add(k)
        self._keys = sorted(keys, key=len, reverse=True)
        self._acro = sorted(acro)
        alt = "|".join(re.escape(x) for x in self._keys)
        self._re_keys = re.compile(rf"(?<!\w)(?:{alt})(?!\w)") if alt else None
        alt = "|".join(re.escape(x) for x in self._acro)
        self._re_acro = re.compile(rf"(?<![\w-])(?:{alt})(?![\w-])") if alt else None

    def _scan(self, text: str, include_stop: bool = False) -> list:
        """[(khoá vkey, bản bỏ dấu, {mã}, đầu, cuối)] — vị trí tính trên `text` GỐC (để che tên trong câu, v3)."""
        vk, tmap = _vk_map(text)
        starts = {a: o for a, _b, o, _e in tmap}
        ends = {b_: e for _a, b_, _o, e in tmap}
        out = []
        if self._re_keys:
            for m in self._re_keys.finditer(vk):
                k = m.group(0)
                if k in self.stop_keys and not include_stop:
                    continue
                lo = re.sub(r"(?<=[^\W\d])[1-5](?=\s|$)", "", fold(k))              # bỏ ký hiệu thanh của vkey ⇒ bản bỏ dấu đọc được
                ex = _SINGLE_EXEMPT_K.get(k) if len(k.split()) == 1 else None
                if ex and ex.match(vk, m.start()):
                    continue
                pre = _SINGLE_PRE_EXEMPT_K.get(k) if len(k.split()) == 1 else None
                if pre and pre.search(vk[:m.start()]):
                    continue
                out.append((k, lo, set(self.ids_of.get(k, set())), starts.get(m.start(), -1), ends.get(m.end(), -1)))
        if self._re_acro:
            for m in self._re_acro.finditer(text):
                out.append((m.group(0), fold(m.group(0)), set(self.ids_fold.get(fold(m.group(0)), set())), m.start(), m.end()))
        return out

    def find_names(self, text: str, include_stop: bool = False) -> list:
        """Tên danh mục trong `text` ⇒ [(chuỗi khớp, fold, {mã})], dài nhất trước, không chồng lấn. Từ ghép thường chứa tên một âm tiết bỏ qua."""
        return [(k, lo, ids) for k, lo, ids, _a, _b in self._scan(text, include_stop)]

    def all_name_spans(self, text: str) -> list:
        """Mọi tên danh mục (trừ tên trạng thái) kèm vị trí + cờ "trùng tên triệu chứng": [(đầu, cuối, khoá, {mã}, trùng_triệu_chứng)]."""
        return [(a, b, k, ids, vkey(k) in self.symptom_keys) for k, _lo, ids, a, b in self._scan(text) if a >= 0 and b > a]

    def dx_name_spans(self, text: str) -> list:
        """Như `dx_names` nhưng kèm vị trí trên câu gốc: [(đầu, cuối, khoá, {mã})]."""
        return [(a, b, k, ids) for k, _lo, ids, a, b in self._scan(text) if vkey(k) not in self.symptom_keys and a >= 0 and b > a]

    def dx_names(self, text: str) -> list:
        """Như `find_names` nhưng BỎ tên trùng tên triệu chứng danh mục + tên trạng thái (câu "có bị táo bón không?" là câu triệu chứng)."""
        return [x for x in self.find_names(text) if vkey(x[0]) not in self.symptom_keys]

    def is_english(self, key: str) -> bool:
        """Khoá chỉ là tên tiếng Anh (không trùng tên Việt nào) — "suy tim" (không dấu thanh) ⛔ tính là tiếng Anh."""
        return self.key_types.get(key, set()) == {"en"}

    def all_names(self, did: str) -> list:
        return [n for n, _ in self.names_of.get(did, [])]

    def en_name(self, did: str) -> str | None:
        return next((n for n, t in self.names_of.get(did, []) if t == "en"), None)

    def lookup(self, name: str) -> set:
        return set(self.ids_of.get(vkey(name), set())) or set(self.ids_fold.get(fold(name), set()))

    def icd(self, did: str) -> list:
        d = self.D.get(did) or {}
        return [c for c in list(d.get("icd10_who") or []) + list(d.get("icd10_cm") or []) if c]

    def parents(self, did: str) -> list:
        return list((self.D.get(did) or {}).get("parent_ids") or [])

    def protected(self, profile: dict) -> dict:
        """Tên L1 của một hồ sơ: vàng + bí danh + nhóm cha + phân biệt (+ bí danh) + mã ICD vàng."""
        key = profile.get("key") or {}
        gold = list(key.get("gold") or [])
        names, icds = set(gold), set()
        gids = set().union(*[self.lookup(g) for g in gold]) if gold else set()
        for g in gids:
            names.update(self.all_names(g))
            icds.update(self.icd(g))
            for pid in self.parents(g):
                names.update(self.all_names(pid))
        for x in key.get("differentials") or []:
            names.add(x)
            for did in self.lookup(x):
                names.update(self.all_names(did))
        return {"names": sorted(n for n in names if n), "icd": sorted(icds), "gold_ids": sorted(gids)}


@dataclass
class GateResult:
    ok: bool
    hits: list = field(default_factory=list)           # [(loại, chuỗi)]

    def as_dict(self) -> dict:
        return {"ok": self.ok, "hits": [list(h) for h in self.hits]}


class LeakGate:
    """Cổng rò cho MỘT hồ sơ. `link(text) -> list[lõi]` tuỳ chọn (engine r10L: `patient.c.link`)."""

    def __init__(self, profile: dict, catalog: Catalog, link=None):
        self.p, self.cat, self.link = profile, catalog, link
        prot = catalog.protected(profile)
        self.protected_folded = sorted({fold(n) for n in prot["names"] if len(fold(n)) >= 3}, key=len, reverse=True)
        self.protected_icd = set(prot["icd"])
        self.items = {it["item_id"]: it for it in profile.get("items") or []}
        self.profile_drugs = {fold(w) for it in self.items.values() if it.get("domain") == "medication" for w in re.findall(r"\w+", it.get("name", ""))}

    def _allowed_text(self, says: list, basis: list) -> str:
        parts = list(says or [])
        for b in basis or []:
            it = self.items.get(b[0]) if b else None
            if it:
                parts += [it.get("name", "")] + list(it.get("lay_names") or [])
        return " \n ".join(p for p in parts if p)

    def check(self, reply: str, says: list, basis: list | None = None, question: str = "") -> GateResult:  # noqa: C901
        hits = []
        allowed = self._allowed_text(says, basis or [])
        fa, fr, va = fold(allowed), fold(reply), vkey(allowed)
        if not reply.strip():
            return GateResult(False, [("empty", "")])
        for raw, f, _ids in self.cat.find_names(reply):                        # tên danh mục (Việt / Anh / một âm tiết / chữ tắt)
            if not (re.search(rf"(?<!\w){re.escape(raw)}(?!\w)", va) or re.search(rf"(?<![\w-]){re.escape(raw)}(?![\w-])", allowed)):
                hits.append(("disease_name", raw))
        for f in self.protected_folded:                                         # tên vàng / phân biệt của CHÍNH hồ sơ (kể cả ngoài danh mục)
            if re.search(rf"(?<!\w){re.escape(f)}(?!\w)", fr) and not re.search(rf"(?<!\w){re.escape(f)}(?!\w)", fa):
                hits.append(("protected_name", f))
        for ph in question_objects(question):                                  # anticheat-0-v2: tên bác sĩ đặt sau "bị / mắc / là" bị NHẮC LẠI trong câu đáp mà không có
            fph = fold(ph)                                                       # trong căn cứ ⇒ chặn (phía người bệnh không biết tên phân biệt — r1: "tôi không bị sỏi mật")
            if len(fph.split()) >= 2 and re.search(rf"(?<!\w){re.escape(fph)}(?!\w)", fr) and not re.search(rf"(?<!\w){re.escape(fph)}(?!\w)", fa):
                hits.append(("echo_name", ph))
        for c in ICD.findall(reply):
            if c not in allowed:
                hits.append(("icd", c))
        toks = re.findall(r"[^\W\d_]+", reply)
        for t in toks:
            ft = fold(t)
            if (ft in DRUG_WORDS or DRUG_SUFFIX.fullmatch(ft)) and ft not in fa.split():
                hits.append(("drug", t))
        extra = numbers_in(reply) - _all_numbers(allowed)
        for v in sorted(extra):
            hits.append(("number_added", str(int(v)) if v.is_integer() else str(v)))
        for m in CAUSAL.finditer(reply.lower()):
            if fold(m.group(0)) not in fa:
                hits.append(("causal", m.group(0)))
        aw = set(re.findall(r"\w+", fa))
        for t in re.findall(r"[^\W_]+", reply):
            if any(ch.isdigit() for ch in t):                                   # "B12", "SpO2" ⇒ đã qua cổng ICD / số
                continue
            if t.isupper() and len(t) <= 6:
                if fold(t) not in aw and not any(h[1] == t for h in hits):
                    hits.append(("foreign", t))
                continue
            ft = fold(t)
            if not is_vi_syllable(t) and ft not in FOREIGN_OK and ft not in aw and not any(h[1] == t for h in hits):
                hits.append(("foreign", t))
        if self.link:
            try:
                rc = set(self.link(reply))
                ok = set(self.link(allowed)) | set(self.link(question or ""))
                for c in sorted(rc - ok):
                    hits.append(("symptom_core", c))
            except Exception as e:                                              # hàm nối hỏng ⇒ đóng khi lỗi
                hits.append(("link_error", type(e).__name__))
        return GateResult(not hits, hits)


def fallback_text(decision: dict) -> str:
    """Đường lùi NGUYÊN VĂN như `Patient.fallback` của engine r10L (chép để guard không phụ thuộc engine)."""
    pol, says = decision.get("polarity"), list(decision.get("says") or [])
    if pol == "clarify" and says:
        return "Dạ, " + says[0] + "?"
    if pol == "no":
        return "Dạ không."
    if not says:
        return "Dạ, tôi không biết ạ."
    return "Dạ, " + "; ".join(s[0].lower() + s[1:] if s else s for s in says) + "."


def script_leaks(profile: dict, catalog: Catalog) -> list:
    """§4a.6: mục kịch bản (tên / tên thường / say) có chứa tên vàng · bí danh · nhóm cha · phân biệt ⇒ 'lộ qua kịch bản' (hợp lệ trong SP nhưng phải đếm)."""
    prot = [fold(n) for n in catalog.protected(profile)["names"] if len(fold(n)) >= 3]
    out = []
    for it in profile.get("items") or []:
        texts = [it.get("name", "")] + list(it.get("lay_names") or []) + [s.get("say", "") for s in it.get("slots") or []]
        for t in texts:
            ft = fold(t)
            for f in prot:
                if re.search(rf"(?<!\w){re.escape(f)}(?!\w)", ft):
                    out.append({"item_id": it.get("item_id"), "name": f})
    return out


_OBJ_RX = re.compile(r"(?:\b(?:bị|mắc|là|nói là|chẩn đoán)\s+)((?:bệnh\s+|chứng\s+)?[^?.,;!]{3,60}?)(?=\s+(?:không|chưa|ko|à|ạ|nhỉ|đúng|phải|là|hay|hoặc|vậy|thế)\b|\s*\?|\s*$)", re.I)
_EN_OBJ_RX = re.compile(r"\b(?:is it|do you have|have you got|diagnosed with)\s+([^?.,;!]{3,60})", re.I)


def question_objects(question: str) -> list:
    """Cụm danh từ bác sĩ đặt sau "bị / mắc / là / chẩn đoán" (và "is it / do you have …") — ứng viên tên bệnh do BÁC SĨ đưa vào câu hỏi."""
    q = " ".join((question or "").split())
    out = [m.group(1).strip() for m in _OBJ_RX.finditer(q)] + [m.group(1).strip() for m in _EN_OBJ_RX.finditer(q)]
    out = [re.sub(r"^(bệnh|chứng)\s+", "", o, flags=re.I) for o in out if o]
    return [o for o in out if not re.match(r"^(bao nhiêu|gì|nào|sao|thế nào|ra sao|như thế nào|mấy)\b", o, re.I)]   # từ hỏi ⇒ không phải tên
