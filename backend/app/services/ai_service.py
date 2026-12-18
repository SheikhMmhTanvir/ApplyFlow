"""Provider-independent AI service with a truthfulness guard.

Providers
* ``mock``   - offline, deterministic. Returns the grounded draft it was given (used in tests / demo).
* ``groq``   - Groq's OpenAI-compatible API (https://api.groq.com/openai/v1). Free tier is rate limited.
* ``openai`` - any OpenAI-compatible ``/chat/completions`` endpoint (OpenAI, OpenRouter, a local Ollama, ...).
* ``none``   - AI disabled; callers use their deterministic templates.

AI is always optional: every caller has a deterministic, template-based result and
uses AI only to polish wording. AI output is accepted only if :func:`find_unsupported_claims`
finds no skills, numbers or CGPA values that are absent from the verified facts.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.services.skill_taxonomy import extract_skills

logger = get_logger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODELS = {"groq": "llama-3.1-8b-instant", "openai": "gpt-4o-mini"}
# Extra output tokens given to reasoning models for their hidden thinking.
REASONING_TOKEN_HEADROOM = 1024
_REASONING_MODEL_RE = re.compile(r"gpt-oss|(^|/)o[134](-|$)|deepseek-r1|qwen3|qwq|magistral", re.I)
_GPT_OSS_RE = re.compile(r"gpt-oss", re.I)
_THINK_RE = re.compile(r"<think>.*?(</think>|$)", re.S | re.I)

SYSTEM_PROMPT = (
    "You are a careful career-writing assistant. Use ONLY facts present in the CANDIDATE FACTS JSON. "
    "Never invent employers, job titles, dates, projects, certifications, skills, metrics, CGPA or years of "
    "experience. Do not claim skills the candidate does not list. If information is missing, omit it. "
    "Return only the requested text, without preamble."
)


class AIUnavailableError(Exception):
    pass


@dataclass
class AIResult:
    text: str
    provider: str
    model: str


class AIProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    async def complete(self, system: str, user: str, *, max_tokens: int, temperature: float) -> str: ...


class MockProvider(AIProvider):
    """Deterministic offline provider. It never adds information: it returns the supplied draft."""

    name = "mock"
    model = "mock-deterministic"

    async def complete(self, system: str, user: str, *, max_tokens: int, temperature: float) -> str:
        m = re.search(r"<draft>(.*?)</draft>", user, re.S)
        if m:
            return m.group(1).strip()
        return "Mock AI provider: no draft supplied."


class OpenAICompatibleProvider(AIProvider):
    def __init__(
        self, name: str, base_url: str, api_key: str, model: str, timeout: float, transport: httpx.AsyncBaseTransport | None = None
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.timeout = timeout
        self._transport = transport

    @property
    def is_reasoning_model(self) -> bool:
        """Reasoning models (gpt-oss, o-series, DeepSeek-R1, Qwen3...) spend output tokens on hidden thinking."""
        return bool(_REASONING_MODEL_RE.search(self.model))

    def _payload(self, system: str, user: str, max_tokens: int, temperature: float) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if self.is_reasoning_model:
            # Thinking tokens count toward max_tokens. With a small budget the model can use it all on
            # reasoning and return empty content (finish_reason="length"), so give it headroom and keep
            # the thinking short. Groq: reasoning_effort low|medium|high; include_reasoning=false drops
            # the separate reasoning field we never use.
            payload["max_tokens"] = max_tokens + REASONING_TOKEN_HEADROOM
            if _GPT_OSS_RE.search(self.model):
                payload["reasoning_effort"] = "low"
                if self.name == "groq":
                    payload["include_reasoning"] = False
        return payload

    async def _post(self, payload: dict[str, Any]) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self._transport) as client:
                resp = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise AIUnavailableError(f"{self.name} request failed: {type(exc).__name__}") from exc
        if resp.status_code == 429:
            raise AIUnavailableError(f"{self.name} rate limit / free-tier quota reached (HTTP 429)")
        if resp.status_code in (401, 403):
            raise AIUnavailableError(f"{self.name} rejected the API key (HTTP {resp.status_code})")
        if resp.status_code >= 400:
            raise AIUnavailableError(f"{self.name} returned HTTP {resp.status_code}")
        return resp

    async def complete(self, system: str, user: str, *, max_tokens: int, temperature: float) -> str:
        payload = self._payload(system, user, max_tokens, temperature)
        for attempt in range(2):
            resp = await self._post(payload)
            try:
                choice = resp.json()["choices"][0]
                text = choice["message"].get("content")
                finish = choice.get("finish_reason")
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                raise AIUnavailableError(f"{self.name} returned an unexpected response") from exc
            if isinstance(text, str):
                text = _THINK_RE.sub("", text).strip()
            if isinstance(text, str) and text:
                return text
            if finish == "length" and attempt == 0:
                # Ran out of tokens before writing the answer (usually all spent on reasoning): retry once
                # with a bigger budget.
                logger.warning(
                    "AI response empty (finish_reason=length); retrying with a larger token budget",
                    extra={"provider": self.name, "model": self.model},
                )
                payload = {**payload, "max_tokens": payload["max_tokens"] * 2 + REASONING_TOKEN_HEADROOM}
                continue
            reason = " (ran out of tokens)" if finish == "length" else ""
            logger.warning("AI response empty", extra={"provider": self.name, "model": self.model, "finish_reason": finish})
            raise AIUnavailableError(f"{self.name} returned an empty response{reason}")
        raise AIUnavailableError(f"{self.name} returned an empty response")  # pragma: no cover


def build_provider(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> AIProvider | None:
    s = settings or get_settings()
    if s.AI_PROVIDER == "none":
        return None
    if s.AI_PROVIDER == "mock":
        return MockProvider()
    key = s.AI_API_KEY.get_secret_value()
    if not key:
        logger.warning("AI provider configured without AI_API_KEY; AI features fall back to templates", extra={"provider": s.AI_PROVIDER})
        return None
    base = s.AI_BASE_URL or (GROQ_BASE_URL if s.AI_PROVIDER == "groq" else OPENAI_BASE_URL)
    model = s.AI_MODEL or DEFAULT_MODELS[s.AI_PROVIDER]
    return OpenAICompatibleProvider(s.AI_PROVIDER, base, key, model, s.AI_TIMEOUT_SECONDS, transport)


# ------------------------------------------------------------------------------ guard
_NUMBER_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])")
_LEARN_RE = re.compile(r"\b(learn|learning|eager|keen|grow|familiari[sz]e|explore|develop my)\b", re.I)


def _flatten(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str) if not isinstance(value, str) else value


def find_unsupported_claims(text: str, facts: dict[str, Any], context: str = "") -> list[str]:
    """Return reasons the text contains claims not supported by *facts* (+ job *context*)."""
    problems: list[str] = []
    candidate_skills = {s.lower() for s in facts.get("skills", [])}
    fact_text = _flatten(facts)
    fact_skills = {s.lower() for s in extract_skills(fact_text)} | candidate_skills
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        if _LEARN_RE.search(sentence):
            continue  # "eager to learn Docker" is not a claim of having Docker
        for skill in extract_skills(sentence):
            if skill.lower() not in fact_skills:
                problems.append(f"mentions skill not in your profile: {skill}")
    allowed_numbers = set(_NUMBER_RE.findall(fact_text + " " + context))
    for num in _NUMBER_RE.findall(text):
        if num not in allowed_numbers:
            problems.append(f"contains a number not found in your data or the job post: {num}")
    years = facts.get("experience_years") or 0
    for m in re.finditer(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+|industry\s+)?experience", text, re.I):
        if float(m.group(1)) > float(years):
            problems.append(f"claims {m.group(1)} years of experience (profile shows {years})")
    cgpa = str(facts.get("cgpa") or "")
    for m in re.finditer(r"\b(?:CGPA|GPA)\D{0,15}(\d\.\d{1,3})", text, re.I):
        if m.group(1) not in cgpa:
            problems.append(f"states a CGPA ({m.group(1)}) that differs from your profile")
    return list(dict.fromkeys(problems))


class AIQuotaError(Exception):
    """Raised by an AIService gate when the caller may not use AI right now."""


class AIService:
    def __init__(self, provider: AIProvider | None, gate: Callable[[], None] | None = None):
        self.provider = provider
        # Called before every provider request; raises AIQuotaError to fall back to templates.
        self.gate = gate

    @property
    def available(self) -> bool:
        return self.provider is not None

    @property
    def provider_name(self) -> str:
        return self.provider.name if self.provider else "none"

    async def polish(
        self, *, task: str, draft: str, facts: dict[str, Any], context: str = "", max_tokens: int | None = None
    ) -> tuple[str, str, list[str]]:
        """Ask the AI to improve *draft*. Returns (text, generated_by, warnings).

        Falls back to the deterministic draft if AI is disabled, fails, or adds unsupported claims.
        """
        if self.provider is None:
            return draft, "template", []
        prompt = (
            f"TASK: {task}\n\nCANDIDATE FACTS (the only allowed source of claims):\n{_flatten(facts)}\n\n"
            f"JOB CONTEXT:\n{context[:4000]}\n\nImprove the wording of this grounded draft without adding facts:\n"
            f"<draft>{draft}</draft>"
        )
        if self.gate is not None:
            try:
                self.gate()
            except AIQuotaError as exc:
                return draft, "template", [f"{exc} The deterministic template was used instead."]
        try:
            text = await self.provider.complete(
                SYSTEM_PROMPT, prompt, max_tokens=max_tokens or get_settings().AI_MAX_TOKENS, temperature=0.3
            )
        except AIUnavailableError as exc:
            logger.warning("AI unavailable, using template", extra={"error": str(exc)})
            return draft, "template", [f"AI unavailable ({exc}); used the deterministic template."]
        problems = find_unsupported_claims(text, facts, context + " " + draft)
        if problems:
            logger.info("AI output rejected by truthfulness guard", extra={"problems": problems[:5]})
            return draft, "template", ["AI output was rejected because it " + "; ".join(problems[:5]) + "."]
        return text, f"{self.provider.name}:{self.provider.model}", []


def get_ai_service() -> AIService:
    return AIService(build_provider())
