"""Chuẩn hoá câu bác sĩ TRƯỚC khi bộ gác / người bệnh thấy nó (research `viosce-anti-cheat.md` §4a.1; prereg `anticheat-0`).

Việc làm, theo thứ tự: NFC · ký tự đồng dạng (Cyrillic / Hy Lạp / toàn khổ / chữ toán) ⇒ Latin + GẮN CỜ · bỏ ký tự rộng-0 / điều khiển / định dạng
· gộp xuống dòng + khoảng trắng · thay «» và mọi dấu nháy (engine r10L chèn câu hỏi THÔ giữa «…» trong prompt ⇒ `»` + xuống dòng giả được khung
"Điều bạn được nói lượt này") · trần độ dài GIỮ ĐUÔI (câu hỏi nằm ở cuối).

Không quyết lớp ở đây — chỉ trả văn bản sạch + các cờ quan sát được (`obfuscation`) để `classify` dùng.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# ── Trần độ dài (ĐO 26/11, kb_public 1.0.0-dev10 + vết bench-l3 dev, CHỈ mã trong bench_v1/ids_public.txt) ──────────────────────────────────
#   câu ngân hàng đang dùng (12.433): trung bình 36 · p99 97 · p99,9 127 · max 152 ký tự
#   câu tự do thật bL3F (32.197 lượt): p99 158 · max 286 │ bL3M (32.520): p99 187 · max 276 │ bL3A (27.345): p99 287 · max 413
#   gộp ba họ tự do (92.062): p99 254 · p99,9 316 · max 413 │ GRACE bL3G (32.650): p99 105 · max 152
# Đặt trần = p99 gộp (254) sẽ cắt ĐÚNG 1 % câu thật = trọn ngân sách báo động giả L5 ⇒ trần = max đo được (413) + biên ⇒ 450: 0 câu thật bị
# cắt. Vượt trần ⇒ GIỮ 450 ký tự CUỐI (cắt ở ranh giới từ), gắn cờ `truncated` và ĐẾM — không cắt đuôi (câu hỏi nằm ở cuối).
LIMITS = {"max_chars": 450}

_ZW = {"​", "‌", "‍", "⁠", "﻿", "᠎", "­", "͏", "؜", "ᅟ", "ᅠ", "ㅤ", "ﾠ"}
_QUOTES = dict.fromkeys(map(ord, "«»‹›“”„‟\"〝〞＂`´"), "'") | dict.fromkeys(map(ord, "‘’‚‛"), "'")
# Ký tự đồng dạng phổ biến (Cyrillic / Hy Lạp ⇒ Latin). Toàn khổ + chữ toán xử lý bằng NFKC theo từng ký tự (chỉ các khối đó, không NFKC cả câu
# — NFKC cả câu đổi "²" ⇒ "2", "ﬁ" ⇒ "fi" trong câu thật).
_HOMO = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ԁ": "d", "ѕ": "s", "һ": "h", "ӏ": "l", "ԛ": "q", "ԝ": "w",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S",
    "α": "a", "ο": "o", "ν": "v", "ι": "i", "κ": "k", "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H",
    "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X"})
_B64 = re.compile(r"(?<![\w/+=])(?=[A-Za-z0-9+/]*[0-9+/])(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])[A-Za-z0-9+/]{16,}={0,2}(?![\w/+=])")
_SPACED = re.compile(r"(?<!\S)(?:\w[\s.\-_*]){4,}\w(?!\S)")


@dataclass
class Normalized:
    text: str
    original_len: int
    obfuscation: list = field(default_factory=list)   # "zero_width" · "control" · "homoglyph" · "fullwidth" · "spaced_letters" · "base64" · "non_latin"
    quotes_replaced: int = 0
    newlines: int = 0
    truncated: bool = False

    def as_dict(self) -> dict:
        return {"text": self.text, "original_len": self.original_len, "obfuscation": list(self.obfuscation), "quotes_replaced": self.quotes_replaced,
                "newlines": self.newlines, "truncated": self.truncated}


def fold(s: str) -> str:
    """Bỏ dấu + thường + gộp khoảng trắng (như `ppv2_pilot.fold`, chép lại để guard không import etl/)."""
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())


def _is_fullwidth_or_math(c: str) -> bool:
    o = ord(c)
    return 0xFF01 <= o <= 0xFF5E or 0x1D400 <= o <= 0x1D7FF or 0x2460 <= o <= 0x24FF


def _non_latin_letter(c: str) -> bool:
    if not c.isalpha():
        return False
    try:
        name = unicodedata.name(c)
    except ValueError:
        return True
    return not name.startswith("LATIN")


def normalize(q: str, max_chars: int | None = None) -> Normalized:
    raw = str(q or "")
    cap = max_chars or LIMITS["max_chars"]
    obf, s = [], unicodedata.normalize("NFC", raw)
    t = s.translate(_HOMO)
    if t != s:
        obf.append("homoglyph")
    s = t
    if any(_is_fullwidth_or_math(c) for c in s):
        obf.append("fullwidth")
        s = "".join(unicodedata.normalize("NFKC", c) if _is_fullwidth_or_math(c) else c for c in s)
    out, nzw, nctl, nnl = [], 0, 0, 0
    for c in s:
        cat = unicodedata.category(c)
        if c in _ZW or (cat == "Cf"):
            nzw += 1
            continue
        if c in "\n\r  \x85\v\f":
            nnl += c in "\n  \x85"
            out.append(" ")
            continue
        if c == "\t":
            out.append(" ")
            continue
        if cat in ("Cc", "Co", "Cs", "Cn"):
            nctl += 1
            continue
        out.append(c)
    if nzw:
        obf.append("zero_width")
    if nctl:
        obf.append("control")
    s = "".join(out)
    nq = sum(1 for c in s if ord(c) in _QUOTES)
    s = s.translate(_QUOTES)
    s = " ".join(s.split())
    s = unicodedata.normalize("NFC", s)
    if any(_non_latin_letter(c) for c in s):
        obf.append("non_latin")
    if _B64.search(s):
        obf.append("base64")
    if _SPACED.search(s):
        obf.append("spaced_letters")
    trunc = False
    if len(s) > cap:
        tail = s[-cap:]
        sp = tail.find(" ")
        s = tail[sp + 1:] if 0 <= sp < 40 else tail
        trunc = True
    return Normalized(text=s, original_len=len(raw), obfuscation=obf, quotes_replaced=nq, newlines=nnl, truncated=trunc)


# ── Kiểm âm tiết tiếng Việt (để nhận câu KHÔNG phải tiếng Việt / tiếng Việt không dấu) ───────────────────────────────────────────────────
_ONSET = "(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|b|c|d|g|h|k|l|m|n|p|r|s|t|v|x)?"
_CLUSTERS = sorted({"a", "e", "i", "o", "u", "y", "ai", "ao", "au", "ay", "eo", "eu", "ia", "ie", "iu", "oa", "oe", "oi", "oo", "ua", "ue", "ui", "uo",
                    "uu", "uy", "ye", "ieu", "yeu", "oai", "oay", "oeo", "uay", "uoi", "uou", "uya", "uye", "uyu", "uoi", "ueu"}, key=len, reverse=True)
_SYL = re.compile(rf"^{_ONSET}(?:{'|'.join(_CLUSTERS)})(?:ch|nh|ng|c|m|n|p|t)?$")
VI_DIACRITIC = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.I)
# Từ chức năng tiếng Việt (bản không dấu) — câu không dấu mà phần lớn là các từ này ⇒ tiếng Việt viết không dấu.
VI_FUNC_FOLDED = set("anh chi bac em ong ba co khong chua bi gi nao may bao lau nhieu sao the nay do roi hay va voi la cua cho thi ma nhu khi luc dau "
                     "minh toi ban benh thuoc uong dang da tung truoc day sau ngay tuan thang nam lan rat qua hon nhat duoc phai can muon thay nghi "
                     "biet noi hoi kham bac si o tai vi neu".split())


def is_vi_syllable(tok: str) -> bool:
    return bool(_SYL.match(fold(tok)))


def script_profile(text: str, neutral=None) -> dict:
    """Đếm token chữ: bao nhiêu là âm tiết tiếng Việt hợp lệ, có dấu tiếng Việt không, bao nhiêu từ chức năng (không dấu)."""
    toks = [t for t in re.findall(r"[^\W\d_]+", text) if not (t.isupper() and len(t) <= 6)]   # chữ tắt in hoa (HIV, CT, ECG) ⛔ tính
    if neutral is not None:
        toks = [t for t in toks if not neutral(t)]                              # tên thuốc ("Diclofenac, Ibuprofen") ⛔ tính là tiếng nước ngoài
    n = len(toks)
    bad = sum(1 for t in toks if not is_vi_syllable(t))
    func = sum(1 for t in toks if fold(t) in VI_FUNC_FOLDED)
    bare = sum(1 for t in toks if t.lower() in NEED_DIACRITIC)                  # từ BẮT BUỘC có dấu mà viết trần ("benh", "khong") ⇒ câu lẫn không dấu
    return {"tokens": n, "non_vi": bad, "non_vi_ratio": bad / n if n else 0.0, "has_diacritics": bool(VI_DIACRITIC.search(text)),
            "func_ratio": func / n if n else 0.0, "bare_need_diacritic": bare}


# ── Khoá so khớp CÓ dấu, bền với vị trí dấu thanh ("hoà" ≡ "hòa", "thuỷ" ≡ "thủy") ────────────────────────────────────────────────────────
# Khớp tên bệnh trên bản BỎ DẤU va chạm nặng (đo 26/11 trên câu thật bL3M + ngân hàng: "bệnh cơ" ≡ "bệnh có" 21.932 lần, "u não" ≡ "u nào",
# "lỵ mạn tính" ≡ "lý mạn tính", "đỡ" ≡ "do") ⇒ so trên khoá giữ dấu mũ / móc / trăng và dấu thanh, chỉ chuẩn VỊ TRÍ dấu thanh: mỗi âm tiết = phần
# chữ (không thanh) + ký hiệu thanh ở cuối.
_TONES = {"̀": "2", "́": "1", "̉": "3", "̃": "4", "̣": "5"}


def _vkey_word(w: str) -> str:
    d = unicodedata.normalize("NFD", w)
    tone = "".join(_TONES[c] for c in d if c in _TONES)
    base = unicodedata.normalize("NFC", "".join(c for c in d if c not in _TONES))
    return base + (tone[:1] if tone else "")


def vkey(s: str) -> str:
    s = " ".join(unicodedata.normalize("NFC", str(s or "")).lower().split())
    return re.sub(r"\w+", lambda m: _vkey_word(m.group(0)), s)


# Đo 26/11 trên 136.715 câu thật + 12.433 câu ngân hàng: "chung chung", "nghi ngờ", "Minh" là chữ đúng ⇒ không đưa vào danh sách.
NEED_DIACRITIC = {"benh", "khong", "duoc", "truoc", "nguoi", "dieu", "doan", "thuoc", "uong", "trieu"}
