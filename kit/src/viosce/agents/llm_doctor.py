"""Sample free-form LLM doctor (prereg `evalkit-0` §2): asks in Vietnamese following the standard history-taking frame, one question per turn, stops by
itself or at the budget, then writes ≤ 10 diagnosis names; names are mapped to catalog ids deterministically (``names.NameResolver``).

Works with any OpenAI-compatible endpoint (vLLM, Ollama, hosted APIs). Plain-text outputs only (no JSON mode / tools needed).
"""
from __future__ import annotations

import hashlib
import re

from ..env import Ask, Diagnose
from .base import Doctor
from .names import NameResolver

SYSTEM = ("Bạn là bác sĩ nội khoa đang khai thác BỆNH SỬ một người bệnh ở phòng khám ngoại trú để chẩn đoán. Bạn chỉ được HỎI: không khám, không chỉ định "
          "xét nghiệm, không khuyên điều trị. Hỏi theo khung bệnh sử chuẩn: lý do đến khám; triệu chứng chính (khởi phát, vị trí, tính chất, hướng lan, "
          "thời gian và tính chất từng cơn hay liên tục, mức độ, yếu tố làm nặng hơn / đỡ hơn, diễn tiến, ảnh hưởng sinh hoạt); các triệu chứng kèm theo; "
          "tuổi, giới; tiền sử bệnh, thuốc đang dùng, dị ứng; thói quen (rượu bia, thuốc lá), nghề nghiệp, tiếp xúc; tiền sử gia đình; với người bệnh nữ: "
          "kinh nguyệt, thai sản. Mỗi lượt hỏi ĐÚNG MỘT câu ngắn, dễ hiểu, bằng tiếng Việt. Người bệnh không biết tên bệnh của mình: đừng hỏi \"có phải bị "
          "bệnh X không\".")
ASK = ("CUỘC HỎI ĐẾN LÚC NÀY\n{transcript}\n\nBạn còn tối đa {left} câu hỏi. Viết câu hỏi tiếp theo có ích nhất cho chẩn đoán — chỉ MỘT câu, không giải "
       "thích. Nếu đã đủ thông tin để chẩn đoán, chỉ viết: KẾT THÚC")
DECIDE_SYSTEM = "Bạn là bác sĩ lâm sàng. Chỉ dựa vào bệnh sử đã hỏi được (chưa có khám, chưa có xét nghiệm)."
DECIDE = ("BỆNH SỬ ĐÃ HỎI ĐƯỢC\n{transcript}\n\nLiệt kê tối đa {k} chẩn đoán có khả năng nhất cho người bệnh này: tên bệnh CỤ THỂ bằng tiếng Việt, khả năng "
          "cao nhất trước, mỗi dòng một tên, không đánh số, không giải thích.")
STOP = re.compile(r"KẾT\s*THÚC|\[DONE\]", re.I)
LEAD = re.compile(r"^\s*(?:[-*•]+|\d+[.)]|bác sĩ\s*:|câu hỏi\s*:|doctor\s*:|question\s*:)\s*", re.I)
PROMPT_SHA = hashlib.sha256("\x1f".join((SYSTEM, ASK, DECIDE_SYSTEM, DECIDE)).encode("utf-8")).hexdigest()[:16]


def parse_question(text: str | None) -> tuple[str | None, bool]:
    if text is None:
        return None, False
    if STOP.search(text) and len(text.strip()) < 40:
        return None, True
    for line in text.splitlines():
        s = LEAD.sub("", line).strip().strip('"“”«»').strip()
        if s:
            if STOP.fullmatch(s):
                return None, True
            return s, False
    return None, False


def parse_diagnoses(text: str | None, k: int = 10) -> list[str]:
    out = []
    for line in (text or "").splitlines():
        for part in (line.split(";") if line.count(";") >= 1 else [line]):
            s = LEAD.sub("", part).strip()
            s = re.sub(r"\(.*?\)", "", s)
            s = re.split(r"\s+[–-]\s+|:", s)[0].strip().strip(".,*\"“”«»").strip()
            if s and len(s) <= 120 and s not in out:
                out.append(s)
    return out[:k]


class LLMDoctor(Doctor):
    name = "llm"

    def __init__(self, client, resolver: NameResolver, max_questions: int = 50, max_dx: int = 10, ask_tokens: int = 256, decide_tokens: int = 512):
        self.client, self.resolver = client, resolver
        self.max_questions, self.max_dx, self.ask_tokens, self.decide_tokens = max_questions, max_dx, ask_tokens, decide_tokens

    def config(self) -> dict:
        return {"name": self.name, "prompt_sha": PROMPT_SHA, "max_questions": self.max_questions, "max_dx": self.max_dx,
                "ask_tokens": self.ask_tokens, "decide_tokens": self.decide_tokens, "role": self.client.cfg.public() if hasattr(self.client, "cfg") else "offline"}

    def reset(self, obs: dict) -> None:
        self.lines = [f"Người bệnh: {obs['opening']}"]
        if obs.get("demographics"):
            self.lines.append(f"Người bệnh: {obs['demographics']}")
        self.asked, self.empty, self.stopped_by = 0, 0, None
        self.dx_raw, self.dx_trace = [], []
        self._pending = None

    def _transcript(self) -> str:
        return "\n".join(self.lines)

    def act(self, obs: dict):
        if "reply" in obs and self._pending is not None:
            self.lines += [f"Bác sĩ: {self._pending}", f"Người bệnh: {obs['reply']}"]
            self._pending = None
        left = min(obs.get("questions_left", 0), self.max_questions - self.asked)
        if obs.get("must_diagnose") or left <= 0:
            self.stopped_by = self.stopped_by or "budget"
            return self._diagnose()
        while True:
            out = self.client.complete(messages=[{"role": "system", "content": SYSTEM},
                                                 {"role": "user", "content": ASK.format(transcript=self._transcript(), left=left)}],
                                       max_tokens=self.ask_tokens)
            q, stop = parse_question(out)
            if stop:
                self.stopped_by = "doctor"
                return self._diagnose()
            if q:
                break
            self.empty += 1
            if self.empty >= 2:
                self.stopped_by = "empty_output"
                return self._diagnose()
        self.asked += 1
        self._pending = q
        return Ask(q, source="free")

    def _diagnose(self):
        out = self.client.complete(messages=[{"role": "system", "content": DECIDE_SYSTEM},
                                             {"role": "user", "content": DECIDE.format(transcript=self._transcript(), k=self.max_dx)}],
                                   max_tokens=self.decide_tokens)
        self.dx_raw = parse_diagnoses(out, self.max_dx)
        ids, self.dx_trace = self.resolver.map_names(self.dx_raw)
        return Diagnose(ids)

    def stats(self) -> dict:
        tr, raw = getattr(self, "dx_trace", []), getattr(self, "dx_raw", [])
        mapped = sum(1 for t in tr if t["id"])
        return {"stopped_by": getattr(self, "stopped_by", None), "questions_asked": getattr(self, "asked", 0), "empty_outputs": getattr(self, "empty", 0),
                "diagnoses_raw": raw, "name_mapping": tr, "names_written": len(raw), "names_mapped": mapped, "names_unmapped": len(raw) - mapped}

    def usage(self) -> dict:
        return self.client.usage.as_dict() if hasattr(self.client, "usage") else {}
