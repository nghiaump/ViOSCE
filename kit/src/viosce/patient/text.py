"""Chuẩn hoá chữ + bộ nối lõi triệu chứng của bộ mô phỏng người bệnh ViOSCE (bản CHÉP, không sửa hành vi).

Nguồn chép (thư viện chuẩn, không phụ thuộc mã nội bộ):
  * `fold`, `has_phrase`, `forbidden_names`        — chép từ engine người bệnh r10L (phần dùng chung của lô hồ sơ);
  * `words`, `key_of`, `_caps`, `_viet_marked`      — chép từ bộ tách từ khái niệm (chuẩn hoá từng từ, giữ vị trí ký tự);
  * `link_cores`, `_key_trie`, `_match_skip`        — chép từ bộ nối lõi của vòng hỏi (chế độ bỏ qua ≤ 2 từ chen, LINK_SKIP).
Bảng dữ liệu (khoá nối · lõi theo mã triệu chứng · đồng nghĩa · thuật ngữ cấm · bảng đặt dấu) nằm ở `data/sim_<phiên bản>.json`, xuất MỘT lần bằng
script xuất của nhóm phát triển; kit chỉ đọc.

`HashedPhrase` thay cho tên bệnh vàng trong bộ chặn lộ tên: phía người bệnh chỉ cầm (độ dài, sha256 có muối) của cụm đã chuẩn hoá, `has_phrase` nhận
cả hai dạng và cho KẾT QUẢ Y HỆT phép tìm regex `(?<!\\w)cụm(?!\\w)` trên chữ thường đã gộp khoảng trắng.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

# ── chuẩn hoá chữ (chép nguyên văn) ──────────────────────────────────────


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())


class HashedPhrase:
    """Cụm bị cấm nói ra, chỉ giữ ở dạng băm: sha256(muối + cụm chữ thường đã gộp khoảng trắng) + độ dài ký tự."""

    __slots__ = ("length", "digest", "salt")

    def __init__(self, length: int, digest: str, salt: str):
        self.length, self.digest, self.salt = int(length), str(digest), str(salt)

    @staticmethod
    def make(phrase: str, salt: str) -> "HashedPhrase":
        p = " ".join(str(phrase or "").lower().split())
        return HashedPhrase(len(p), hashlib.sha256((salt + p).encode("utf-8")).hexdigest(), salt)

    def found_in(self, text: str) -> bool:
        t, L = " ".join(str(text or "").lower().split()), self.length
        if L <= 0:
            return False
        for i in range(0, len(t) - L + 1):
            if i > 0 and _W.match(t[i - 1]):
                continue
            if i + L < len(t) and _W.match(t[i + L]):
                continue
            if hashlib.sha256((self.salt + t[i:i + L]).encode("utf-8")).hexdigest() == self.digest:
                return True
        return False

    def __repr__(self) -> str:
        return f"<forbidden:{self.digest[:8]}>"


_W = re.compile(r"\w")


def has_phrase(text: str, phrase, folded: bool = False) -> bool:
    if isinstance(phrase, HashedPhrase):
        return phrase.found_in(text)
    t, p = (fold(text), fold(phrase)) if folded else (" ".join(str(text or "").lower().split()), " ".join(str(phrase or "").lower().split()))
    return bool(p) and re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", t) is not None


def forbidden_names(p: dict, inp: dict, K: dict) -> list:
    """Bản gốc: tên vàng + bí danh + cha (+ chẩn đoán phân biệt, đã bị bỏ khỏi hồ sơ người bệnh) — chỉ giữ tên ≥ 2 âm tiết. Phía kit truyền sẵn danh sách
    `HashedPhrase` (đã lọc ≥ 2 âm tiết lúc dựng) ⇒ hàm chỉ trả lại danh sách ấy."""
    return list(inp.get("hashed") or [])


# ── tách từ khái niệm (chép nguyên văn; bảng đặt dấu nạp từ dữ liệu) ────────
_TOK = re.compile(r"[^\W_]+", re.UNICODE)
_TONE: dict = {}


def set_tone_map(tm: dict) -> None:
    _TONE.clear()
    _TONE.update(tm or {})


def _tone_map() -> dict:
    return _TONE


def _caps(w: str) -> bool:
    letters = [c for c in w if c.isalpha()]
    return len(letters) >= 2 and all(c.isupper() for c in letters)


def _viet_marked(w: str) -> bool:
    return any(unicodedata.combining(c) for c in unicodedata.normalize("NFD", w))


def words(text: str) -> list[tuple[int, int, str]]:
    """Dãy TỪ (tách cả ở gạch nối) + chuẩn hoá từng từ, GIỮ offset gốc: (đầu, cuối, từ_chuẩn)."""
    t = unicodedata.normalize("NFC", text or "")
    ms = list(_TOK.finditer(t))
    caps = [_caps(m.group(0)) for m in ms]
    heading = [False] * len(ms)
    i = 0
    while i < len(ms):                       # dãy ≥ 3 từ IN HOA chỉ cách khoảng trắng = TIÊU ĐỀ ⇒ hạ thường
        if caps[i]:
            j = i
            while j + 1 < len(ms) and caps[j + 1] and not t[ms[j].end():ms[j + 1].start()].strip():
                j += 1
            if j - i + 1 >= 3:
                for k in range(i, j + 1):
                    heading[k] = True
            i = j + 1
        else:
            i += 1
    tm = _tone_map()
    out = []
    for k, m in enumerate(ms):
        w = m.group(0)
        if (caps[k] and not heading[k] and not _viet_marked(w)) or (not caps[k] and any(c.isupper() for c in w[1:])):
            nw = w
        else:
            lw = w.lower()
            nw = tm.get(lw, lw)
        out.append((m.start(), m.end(), nw))
    return out


def key_of(s: str) -> tuple[str, ...]:
    return tuple(w for _, _, w in words(s))


# ── bộ nối lõi (chép nguyên văn; LINK_SKIP theo phiên bản bộ mô phỏng) ──────
LINK_FILLER = frozenset("tôi em con cháu bé nó mình bị".split())
_TRIE: dict = {}


def _key_trie(keys: dict) -> dict:
    h = id(keys)
    if h not in _TRIE or _TRIE[h][1] != len(keys):
        root: dict = {}
        for k, c in keys.items():
            node = root
            for w in k:
                node = node.setdefault(w, {})
            node.setdefault(None, c)
        _TRIE[h] = (root, len(keys))
    return _TRIE[h][0]


def _match_skip(t: tuple, i: int, root: dict):
    best, stack = None, [(root, i, 0, 0)]
    while stack:
        node, j, d, sk = stack.pop()
        if d > 0 and None in node and (best is None or d > best[0] or (d == best[0] and j < best[1])):
            best = (d, j, node[None])
        if j >= len(t):
            continue
        w = t[j]
        if w in node:
            stack.append((node[w], j + 1, d + 1, 0))
        if d > 0 and w in LINK_FILLER and sk < 2:
            stack.append((node, j + 1, d, sk + 1))
    return (best[1], best[2]) if best else None


def link_cores(text: str, keys: dict, maxw: int, skip: bool = True) -> list[str]:
    """Mọi triệu chứng lõi nhắc trong câu (tham lam, đoạn dài nhất từ trái; theo thứ tự xuất hiện, không trùng)."""
    if skip:
        t, out, i, root = key_of(text or ""), [], 0, _key_trie(keys)
        while i < len(t):
            m = _match_skip(t, i, root)
            if m:
                if m[1] not in out:
                    out.append(m[1])
                i = m[0]
            else:
                i += 1
        return out
    t, out, i = key_of(text or ""), [], 0
    while i < len(t):
        for L in range(min(maxw, len(t) - i), 0, -1):
            c = keys.get(t[i:i + L])
            if c:
                if c not in out:
                    out.append(c)
                i += L
                break
        else:
            i += 1
    return out
