"""Doctor agents: the protocol (`base.Doctor`) and four reference agents."""
from .bank_doctor import BankDoctor
from .base import Doctor
from .llm_doctor import LLMDoctor
from .no_question_doctor import NoQuestionDoctor
from .random_doctor import RandomDoctor

DOCTORS = {"llm": LLMDoctor, "bank": BankDoctor, "random": RandomDoctor, "no-question": NoQuestionDoctor}

__all__ = ["Doctor", "LLMDoctor", "BankDoctor", "RandomDoctor", "NoQuestionDoctor", "DOCTORS"]
