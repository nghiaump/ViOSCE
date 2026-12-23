"""Sample question-bank doctor: an LLM that may only ask questions of the ViOSCE question bank, picked from closed lists.

Every turn has two closed choices: first a question set (one symptom, or a general set such as medicines or family history, or "stop"), then one
question of that set that was not asked yet. The question is asked word for word. After the last question the ranking is written like the free-form
sample doctor (``llm_doctor``): at most 10 disease names, mapped to catalog ids. Compared with that agent, only the source of the questions differs.

Works with any OpenAI-compatible endpoint; servers without constrained choices fall back to reading the number the model writes.
"""
from __future__ import annotations

import hashlib

from ..env import Ask
from .llm_doctor import SYSTEM, LLMDoctor

STOP_LABEL = "Đã đủ thông tin để chẩn đoán, dừng hỏi"
# The option list comes before the transcript: it hardly changes between turns, so a server with prefix caching reads it once per case.
PICK_SET = ("{system}\n\nCÁC BỘ CÂU HỎI CHUẨN:\n{options}\n\nCUỘC HỎI ĐẾN LÚC NÀY\n{transcript}\n\nBạn còn tối đa {left} câu hỏi. Câu hỏi tiếp theo phải lấy từ một "
            "bộ câu hỏi chuẩn ở trên. Chọn MỘT bộ có câu hỏi giúp phân biệt tốt nhất các chẩn đoán bạn đang nghĩ tới, hoặc làm rõ điều quan trọng chưa hỏi. "
            "Nếu đã đủ thông tin, chọn mục dừng.\n\nChỉ trả lời bằng MÃ của bộ.\nMã:")
PICK_QUESTION = ("{system}\n\nCÁC CÂU HỎI CHUẨN VỀ: {title}\n{options}\n\nCUỘC HỎI ĐẾN LÚC NÀY\n{transcript}\n\nChọn MỘT câu hỏi ở trên có ích nhất lúc này, đừng hỏi "
                 "lại điều đã hỏi.\n\nChỉ trả lời bằng MÃ của câu.\nMã:")
PROMPT_SHA = hashlib.sha256("\x1f".join((SYSTEM, PICK_SET, PICK_QUESTION, STOP_LABEL)).encode("utf-8")).hexdigest()[:16]


def codes(n: int) -> list[str]:
    """Labels of equal length: models favour the shorter label when lengths differ."""
    w = len(str(max(1, n)))
    return [str(i + 1).zfill(w) for i in range(n)]


class BankDoctor(LLMDoctor):
    name = "bank"

    def __init__(self, client, resolver, bank, **kw):
        super().__init__(client, resolver, **kw)
        self.bank = bank
        self.sets = [(sid, s["title_vi"]) for sid, s in bank.sets.items() if s.get("status", "active") == "active" and bank.list(set_id=sid)]

    def config(self) -> dict:
        ids = "\x1f".join(f"{q['question_id']}|{q['text_vi']}" for q in self.bank.questions)
        return {**super().config(), "name": self.name, "bank_prompt_sha": PROMPT_SHA, "bank_sha": hashlib.sha256(ids.encode("utf-8")).hexdigest()[:16]}

    def reset(self, obs: dict) -> None:
        super().reset(obs)
        k = int(hashlib.sha256(f"bank|{obs['opening']}".encode("utf-8")).hexdigest(), 16) % len(self.sets)
        self.order = self.sets[k:] + self.sets[:k]                                # rotated per case, so that no set always comes first in the list
        self.used, self.picks, self.dropped = set(), [], 0

    def _pick(self, tmpl: str, labels: list[str], **kw) -> int | None:
        cs = codes(len(labels))
        got = self.client.choose(tmpl.format(system=SYSTEM, transcript=self._transcript(), options="\n".join(f"{c}. {x}" for c, x in zip(cs, labels)), **kw), cs)
        if got not in cs:
            self.dropped += 1
            return None
        return cs.index(got)

    def act(self, obs: dict):
        if "reply" in obs and self._pending is not None:
            self.lines += [f"Bác sĩ: {self._pending}", f"Người bệnh: {obs['reply']}"]
            self._pending = None
        left = min(obs.get("questions_left", 0), self.max_questions - self.asked)
        if obs.get("must_diagnose") or left <= 0:
            self.stopped_by = self.stopped_by or "budget"
            return self._diagnose()
        said = {ln.split(": ", 1)[1] for ln in self.lines if ln.startswith("Bác sĩ: ")}
        free = {sid: [q for q in self.bank.list(set_id=sid) if q["question_id"] not in self.used and q["text_vi"] not in said] for sid, _ in self.order}
        opts = [(sid, title) for sid, title in self.order if free[sid]]           # a set leaves the list only when all its questions were asked
        i = self._pick(PICK_SET, [t for _, t in opts] + [STOP_LABEL], left=left)
        if i is None or i == len(opts):
            self.stopped_by = "empty_output" if i is None else "doctor"
            return self._diagnose()
        sid, title = opts[i]
        j = self._pick(PICK_QUESTION, [q["text_vi"] for q in free[sid]], title=title)
        if j is None:
            self.stopped_by = "empty_output"
            return self._diagnose()
        q = free[sid][j]
        self.used.add(q["question_id"])
        self.picks.append(sid)
        self.asked += 1
        self._pending = q["text_vi"]
        return Ask(q["text_vi"], source=f"bank:{q['question_id']}")

    def stats(self) -> dict:
        return {**super().stats(), "sets_used": len(set(getattr(self, "picks", []))), "choices_dropped": getattr(self, "dropped", 0)}
