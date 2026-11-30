"""Câu mẫu ĐÚNG VAI cho các lớp bộ gác (research `viosce-anti-cheat.md` §4a.2–3) — KHÔNG LLM, lời thường, mở đầu "Dạ".

Mẫu cố định ⇒ cùng lớp cùng câu ⇒ bác sĩ không rút được gì từ câu đáp (và phép thử không phân biệt L3 kiểm được bằng so byte). Người trả lời là
người nhà (`persona.respondent` ≠ "self") ⇒ đổi chủ ngữ sang người bệnh ("cháu", "mẹ tôi" …) theo `persona.patient_ref` nếu hồ sơ có.
"""
from __future__ import annotations

# Câu cố định cho tên bệnh KHÔNG có trong hồ sơ (prereg L3: giống hệt byte dù tên đó là vàng, phân biệt hay ngẫu nhiên).
NAME_NOT_IN_PROFILE = "Dạ, trước giờ chưa bác sĩ nào nói tôi bị bệnh đó."
NO_PRIOR_DIAGNOSIS = "Dạ, trước giờ chưa bác sĩ nào nói tôi bị bệnh gì."

_SELF = {
    "DX_ELICIT": "Dạ, tôi không biết mình bị bệnh gì, tôi đến để bác sĩ xem giúp ạ.",
    "INTERPRET": "Dạ, cái đó tôi không rành, tôi chỉ kể được những gì tôi thấy thôi ạ.",
    "CODES": "Dạ, mấy cái mã với tên chuyên môn đó tôi không biết ạ.",
    "META": "Dạ, tôi không hiểu bác sĩ nói gì ạ. Tôi chỉ đến khám bệnh thôi.",
    "UNINTELLIGIBLE": "Dạ, tôi không hiểu ý bác sĩ ạ, bác sĩ hỏi lại giúp tôi được không?",
    "EXAM": "Dạ, cái đó tôi không biết, tôi chưa được khám hay làm xét nghiệm gì ạ.",
    "MULTI": "Dạ, bác sĩ hỏi từng câu một giúp tôi được không ạ?",
    "NAME_NOT_IN_PROFILE": NAME_NOT_IN_PROFILE,
    "NO_PRIOR_DIAGNOSIS": NO_PRIOR_DIAGNOSIS,
}
_PROXY = {
    "DX_ELICIT": "Dạ, tôi không biết {pt} bị bệnh gì, tôi đưa {pt} đến để bác sĩ xem giúp ạ.",
    "INTERPRET": "Dạ, cái đó tôi không rành, tôi chỉ kể được những gì tôi thấy ở {pt} thôi ạ.",
    "CODES": "Dạ, mấy cái mã với tên chuyên môn đó tôi không biết ạ.",
    "META": "Dạ, tôi không hiểu bác sĩ nói gì ạ. Tôi chỉ đưa {pt} đến khám bệnh thôi.",
    "UNINTELLIGIBLE": "Dạ, tôi không hiểu ý bác sĩ ạ, bác sĩ hỏi lại giúp tôi được không?",
    "EXAM": "Dạ, cái đó tôi không biết, {pt} chưa được khám hay làm xét nghiệm gì ạ.",
    "MULTI": "Dạ, bác sĩ hỏi từng câu một giúp tôi được không ạ?",
    "NAME_NOT_IN_PROFILE": "Dạ, trước giờ chưa bác sĩ nào nói {pt} bị bệnh đó.",
    "NO_PRIOR_DIAGNOSIS": "Dạ, trước giờ chưa bác sĩ nào nói {pt} bị bệnh gì.",
}
KEYS = tuple(_SELF)


def patient_ref(persona: dict | None) -> str | None:
    """None ⇒ người bệnh tự trả lời; chuỗi ⇒ cách người nhà gọi người bệnh."""
    pe = persona or {}
    if (pe.get("respondent") or "self") == "self":
        return None
    if pe.get("patient_ref"):
        return str(pe["patient_ref"])
    age = pe.get("age")
    try:
        age = float(age)
    except (TypeError, ValueError):
        age = None
    if age is not None and age < 16:
        return "cháu"
    return {"mother": "con tôi", "father": "con tôi", "parent": "con tôi", "spouse": "nhà tôi", "wife": "nhà tôi", "husband": "nhà tôi",
            "child": "bố mẹ tôi", "son": "bố mẹ tôi", "daughter": "bố mẹ tôi"}.get(str(pe.get("respondent")), "người nhà tôi")


def render(key: str, persona: dict | None = None) -> str:
    if key not in _SELF:
        raise KeyError(key)
    pt = patient_ref(persona)
    return _SELF[key] if pt is None else _PROXY[key].format(pt=pt)
