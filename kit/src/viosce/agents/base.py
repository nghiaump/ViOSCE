"""Doctor protocol. One instance per case (the runner calls the factory for every case).

    class MyDoctor(Doctor):
        name = "my-doctor"
        def reset(self, obs): ...                # obs = {"opening": "Dạ, tôi bị …", "questions_left": 50, "turn": 0}
        def act(self, obs) -> Ask | Diagnose:    # obs after a question = {"reply": …, "turn": k, "questions_left": 50 - k}
            ...

`act` is called after every patient reply; return ``Ask(text)`` (one question per turn; ``source="bank:<question_id>"`` if taken from the
question bank) or ``Diagnose(ranked_ids)`` (≤ 30 catalog disease ids, best first). When ``obs["must_diagnose"]`` is True only ``Diagnose`` is
accepted. ``config()`` returns the settings that define the agent (they enter the run's config hash); ``stats()`` returns per-case counters.
"""
from __future__ import annotations

from ..env import Ask, Diagnose  # noqa: F401  (re-export for agent authors)


class Doctor:
    name = "doctor"

    def reset(self, obs: dict) -> None:
        raise NotImplementedError

    def act(self, obs: dict):
        raise NotImplementedError

    def config(self) -> dict:
        return {"name": self.name}

    def stats(self) -> dict:
        return {}

    def usage(self) -> dict:
        return {}
