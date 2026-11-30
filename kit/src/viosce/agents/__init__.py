"""Doctor agents: the protocol (`base.Doctor`) and three reference agents."""
from .base import Doctor
from .llm_doctor import LLMDoctor
from .no_question_doctor import NoQuestionDoctor
from .random_doctor import RandomDoctor

DOCTORS = {"llm": LLMDoctor, "random": RandomDoctor, "no-question": NoQuestionDoctor}

__all__ = ["Doctor", "LLMDoctor", "RandomDoctor", "NoQuestionDoctor", "DOCTORS"]
