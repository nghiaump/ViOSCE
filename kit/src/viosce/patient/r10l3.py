"""Bản vá r10L-3 của engine người bệnh ViOSCE (câu hỏi dị ứng không đi lối tắt "thuốc nào") — bản CHÉP CƠ HỌC (sha256 nguồn 2c4be62673aa9ed3).

SINH TỰ ĐỘNG; KHÔNG sửa tay. Chỉ giữ `allergy_head` + `make_domain` (+ hằng); kit áp bản vá bằng lớp con (`cert.patient_class`), không sửa module engine.
"""
from __future__ import annotations

import re


PATIENT_VER = 'r10L-3'


ALLERGY = re.compile('dị ứng')


DRUG_CLASS = re.compile('\\b(thuốc|chống|kháng|trị|chữa|giảm)\\s*$')


def allergy_head(PE, ql: str) -> bool:
    for m in ALLERGY.finditer(ql):
        pre = ql[:m.start()]
        if PE.CTX_PRE_DOM.search(pre[-30:]) or DRUG_CLASS.search(pre):
            continue
        return True
    return False


def make_domain(PE, orig):

    def _domain(self, q: str) -> str | None:
        ql = q.lower()
        if allergy_head(PE, ql):
            for d, pat in PE.DOMAIN_WORDS:
                for m in re.finditer(pat, ql, re.I):
                    if not PE.CTX_PRE_DOM.search(ql[:m.start()][-30:]):
                        return d
            return None
        return orig(self, q)
    _domain.r10l3 = True
    return _domain
