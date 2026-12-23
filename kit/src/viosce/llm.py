"""OpenAI-compatible client, one configuration per role (doctor / patient).

Request bodies for the patient reproduce the maintainers' internal client exactly:
  * generation: ``{model, temperature, max_tokens, messages: [{role: user, content: prompt}]}`` (no system prompt, no seed unless configured);
    a reply cut by ``finish_reason == "length"`` is treated as *no reply* (None), never passed on half-written;
  * closed choice: same body + ``structured_outputs = {"choice": labels}``, ``max_tokens = 8``; a label outside the list ⇒ None and counted
    (never clamped to the nearest option).
If a server rejects ``structured_outputs`` the client falls back to ``guided_choice`` (older vLLM) and then to plain generation with an exact-label
parse; the run is then labelled "custom" (see ``choice_mode``). Infrastructure failures (connection, timeout, 5xx) are retried with a linear back-off
and finally raised as :class:`InfraError` so the runner can record them separately from scored zeros.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
from dataclasses import dataclass, field

THINK = re.compile(r"<think>.*?</think>", re.S)


class InfraError(RuntimeError):
    """Endpoint unreachable / timed out / server error after retries — not a property of the agent."""


@dataclass
class RoleConfig:
    base_url: str = ""
    model: str = ""
    api_key: str = "EMPTY"
    temperature: float = 0.0
    seed: int | None = None
    timeout: float = 300.0
    max_retries: int = 3
    extra_body: dict = field(default_factory=dict)
    token_param: str = "max_tokens"                   # "max_completion_tokens" for APIs that reject max_tokens (e.g. OpenAI reasoning models)

    def public(self) -> dict:
        """Settings that define the role (no key, no URL) — part of the run's config hash."""
        d = {"model": self.model, "temperature": self.temperature, "seed": self.seed, "extra_body": self.extra_body}
        if self.token_param != "max_tokens":
            d["token_param"] = self.token_param
        return d


class Usage:
    FIELDS = ("calls", "prompt_tokens", "completion_tokens", "truncated", "dropped", "retries", "infra_errors", "constraint_ignored", "memo_hits")

    def __init__(self):
        self.lock = threading.Lock()
        self.c = {k: 0 for k in self.FIELDS}

    def add(self, **kw):
        with self.lock:
            for k, v in kw.items():
                self.c[k] = self.c.get(k, 0) + (v or 0)

    def as_dict(self) -> dict:
        with self.lock:
            return dict(self.c)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


class RoleClient:
    """Thread-safe client for one role. ``child()`` gives a per-episode view (own usage counters, shared connection and choice mode)."""

    def __init__(self, cfg: RoleConfig, role: str, _shared: dict | None = None):
        self.cfg, self.role = cfg, role
        self.usage = Usage()
        self._shared = _shared if _shared is not None else {"client": None, "mode": "structured_outputs", "lock": threading.Lock(), "parent": None}
        self._parent_usage = None

    def child(self) -> "RoleClient":
        c = RoleClient(self.cfg, self.role, self._shared)
        c._parent_usage = self.usage
        return c

    @property
    def choice_mode(self) -> str:
        return self._shared["mode"]

    def _count(self, **kw):
        self.usage.add(**kw)
        if self._parent_usage is not None:
            self._parent_usage.add(**kw)

    def _client(self):
        with self._shared["lock"]:
            if self._shared["client"] is None:
                try:
                    import openai
                except ImportError as e:  # pragma: no cover
                    raise SystemExit("viosce needs the `openai` package: pip install openai") from e
                self._shared["client"] = openai.OpenAI(base_url=self.cfg.base_url, api_key=self.cfg.api_key or "EMPTY",
                                                       timeout=self.cfg.timeout, max_retries=0)
            return self._shared["client"]

    def _create(self, messages: list, max_tokens: int, temperature: float | None, extra: dict | None):
        import openai
        kw = {"model": self.cfg.model, "messages": messages, self.cfg.token_param: max_tokens,
              "temperature": self.cfg.temperature if temperature is None else temperature}
        if self.cfg.seed is not None:
            kw["seed"] = self.cfg.seed
        body = {**(self.cfg.extra_body or {}), **(extra or {})}
        if body:
            kw["extra_body"] = body
        last = None
        for attempt in range(self.cfg.max_retries + 1):
            try:
                return self._client().chat.completions.create(**kw)
            except openai.BadRequestError:
                raise
            except (openai.APIConnectionError, openai.APITimeoutError, openai.InternalServerError, openai.RateLimitError) as e:
                last = e
                self._count(retries=1)
                if attempt < self.cfg.max_retries:
                    time.sleep(1.5 * (attempt + 1))
            except openai.APIStatusError as e:
                if getattr(e, "status_code", 0) >= 500:
                    last = e
                    self._count(retries=1)
                    if attempt < self.cfg.max_retries:
                        time.sleep(1.5 * (attempt + 1))
                    continue
                raise
        self._count(infra_errors=1)
        raise InfraError(f"{self.role} endpoint failed after {self.cfg.max_retries + 1} attempts: {type(last).__name__}: {last}")

    def complete(self, prompt: str | None = None, *, messages: list | None = None, max_tokens: int = 256,
                 temperature: float | None = None, strip_think: bool = True) -> str | None:
        """One generation. Returns the stripped text, or None when the reply was cut (finish_reason = length)."""
        msgs = messages if messages is not None else [{"role": "user", "content": prompt}]
        r = self._create(msgs, max_tokens, temperature, None)
        ch = r.choices[0]
        u = getattr(r, "usage", None)
        self._count(calls=1, prompt_tokens=getattr(u, "prompt_tokens", 0) if u else 0, completion_tokens=getattr(u, "completion_tokens", 0) if u else 0)
        if ch.finish_reason == "length":
            self._count(truncated=1)
            return None
        out = ch.message.content or ""
        if strip_think:
            out = THINK.sub("", out)
        return out.strip()

    def choose(self, prompt: str, labels: list[str], max_tokens: int = 8) -> str | None:
        """Closed choice among ``labels``; returns the label or None (out-of-list ⇒ None + counted)."""
        import openai
        msgs = [{"role": "user", "content": prompt}]
        while True:
            mode = self._shared["mode"]
            extra = {"structured_outputs": {"choice": labels}} if mode == "structured_outputs" else \
                {"guided_choice": labels} if mode == "guided_choice" else None
            try:
                r = self._create(msgs, max_tokens, None, extra)
                break
            except openai.BadRequestError:
                if mode == "plain":
                    raise
                with self._shared["lock"]:
                    if self._shared["mode"] == mode:
                        self._shared["mode"] = "guided_choice" if mode == "structured_outputs" else "plain"
        ch = r.choices[0]
        u = getattr(r, "usage", None)
        self._count(calls=1, prompt_tokens=getattr(u, "prompt_tokens", 0) if u else 0, completion_tokens=getattr(u, "completion_tokens", 0) if u else 0)
        got = (ch.message.content or "").strip()
        if got in labels:
            return got
        if mode != "plain":
            self._count(constraint_ignored=1)               # a constrained server never returns this ⇒ the server ignored the constraint
        m = re.match(r"\s*(\d+)", got) if mode == "plain" else None
        if m and m.group(1) in labels:
            return m.group(1)
        self._count(dropped=1)
        return None


# ── offline clients (tests, dry fidelity) ────────────────────────────────────
class HashClient:
    """Deterministic offline stand-in for an LLM: choices = sha256(prompt, labels) mod n; generation echoes the first '- ' line of the prompt.
    Two implementations that build byte-identical prompts get identical answers — used to check a port end to end without a GPU."""

    role, choice_mode = "patient", "offline"

    def __init__(self):
        self.usage = Usage()

    def child(self):
        return self

    def _count(self, **kw):
        self.usage.add(**kw)

    def complete(self, prompt: str | None = None, *, messages: list | None = None, max_tokens: int = 256, temperature=None, strip_think=True):
        p = prompt if prompt is not None else "\n".join(m["content"] for m in messages)
        self._count(calls=1)
        if "KHÔNG có điều bác sĩ hỏi" in p:
            return "Dạ không."
        m = re.search(r"\n- (.+)", p)
        return "Dạ, " + (m.group(1) if m else "") if m else "Dạ."

    def choose(self, prompt: str, labels: list[str], max_tokens: int = 8):
        self._count(calls=1)
        h = int(hashlib.sha256((prompt + "\x1f" + "\x1f".join(labels)).encode("utf-8")).hexdigest(), 16)
        return labels[h % len(labels)]


class ScriptedClient(HashClient):
    """Offline patient for smoke tests: always picks the LAST option of a closed choice (the engine's 'none / other' option in most lists)."""

    def choose(self, prompt: str, labels: list[str], max_tokens: int = 8):
        self._count(calls=1)
        return labels[-1]
