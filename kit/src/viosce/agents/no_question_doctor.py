"""Floor for gate B: the sample LLM doctor with 0 questions — diagnoses from the opening statement only, same name ⇒ id mapping."""
from __future__ import annotations

from .llm_doctor import LLMDoctor


class NoQuestionDoctor(LLMDoctor):
    name = "no-question"

    def __init__(self, client, resolver, **kw):
        kw["max_questions"] = 0
        super().__init__(client, resolver, **kw)
