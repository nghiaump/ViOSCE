"""Random doctor (offline smoke tests, no LLM): asks a few random bank questions (seeded per case), then ranks 30 random active catalog ids."""
from __future__ import annotations

import hashlib
import random

from ..env import Ask, Diagnose
from .base import Doctor


class RandomDoctor(Doctor):
    name = "random"

    def __init__(self, bank, diseases: dict, seed: int = 0, max_questions: int = 8):
        self.bank, self.seed, self.max_questions = bank, seed, max_questions
        self.ids = sorted(d for d, x in diseases.items() if x.get("status", "active") == "active")

    def config(self) -> dict:
        return {"name": self.name, "seed": self.seed, "max_questions": self.max_questions}

    def reset(self, obs: dict) -> None:
        h = int(hashlib.sha256(f"{self.seed}|{obs['opening']}".encode("utf-8")).hexdigest(), 16)
        self.rng = random.Random(h)
        self.n = self.rng.randint(1, self.max_questions)
        self.asked = 0

    def act(self, obs: dict):
        if obs.get("must_diagnose") or self.asked >= self.n:
            return Diagnose(self.rng.sample(self.ids, min(30, len(self.ids))))
        q = self.rng.choice(self.bank.questions)
        self.asked += 1
        return Ask(q["text_vi"], source=f"bank:{q['question_id']}")

    def stats(self) -> dict:
        return {"stopped_by": "doctor"}
