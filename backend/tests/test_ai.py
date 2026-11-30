from __future__ import annotations

import json

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.services.ai_service import (
    AIService,
    AIUnavailableError,
    MockProvider,
    OpenAICompatibleProvider,
    build_provider,
    find_unsupported_claims,
)

FACTS = {
    "full_name": "Test Candidate",
    "skills": ["Python", "FastAPI"],
    "experience_years": 0.5,
    "cgpa": "3.62/4.00",
    "projects": [{"name": "Task API"}],
    "graduation_year": 2025,
}


def provider(handler) -> OpenAICompatibleProvider:  # type: ignore[no-untyped-def]
    return OpenAICompatibleProvider("groq", "https://api.groq.test/openai/v1", "k", "m", 5, httpx.MockTransport(handler))


def ok(text: str):  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer k" and body["model"] == "m"
        assert "CANDIDATE FACTS" in body["messages"][1]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    return handler


def test_provider_selection() -> None:
    assert isinstance(build_provider(Settings(AI_PROVIDER="mock")), MockProvider)
    assert build_provider(Settings(AI_PROVIDER="none")) is None
    assert build_provider(Settings(AI_PROVIDER="groq", AI_API_KEY=SecretStr(""))) is None  # missing key -> templates
    p = build_provider(Settings(AI_PROVIDER="groq", AI_API_KEY=SecretStr("abc")))
    assert isinstance(p, OpenAICompatibleProvider) and p.base_url.endswith("groq.com/openai/v1")
    assert "abc" not in repr(Settings(AI_PROVIDER="groq", AI_API_KEY=SecretStr("abc")))


async def test_mock_provider_returns_grounded_draft() -> None:
    text, by, warnings = await AIService(MockProvider()).polish(task="t", draft="I know Python.", facts=FACTS)
    assert (text, by, warnings) == ("I know Python.", "mock:mock-deterministic", [])


async def test_openai_compatible_success() -> None:
    svc = AIService(provider(ok("I build APIs with Python and FastAPI.")))
    text, by, warnings = await svc.polish(task="t", draft="d", facts=FACTS)
    assert text == "I build APIs with Python and FastAPI." and by == "groq:m" and not warnings


@pytest.mark.parametrize("status", [429, 401, 500])
async def test_provider_failures_fall_back_to_template(status: int) -> None:
    svc = AIService(provider(lambda r: httpx.Response(status, json={})))
    text, by, warnings = await svc.polish(task="t", draft="Template text.", facts=FACTS)
    assert text == "Template text." and by == "template" and "AI unavailable" in warnings[0]


async def test_malformed_and_network_errors() -> None:
    with pytest.raises(AIUnavailableError):
        await provider(lambda r: httpx.Response(200, json={"nope": 1})).complete("s", "u", max_tokens=5, temperature=0)

    def boom(r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("t")

    with pytest.raises(AIUnavailableError):
        await provider(boom).complete("s", "u", max_tokens=5, temperature=0)


async def test_fabrications_are_rejected() -> None:
    svc = AIService(provider(ok("I have 5 years of experience with Kubernetes and a CGPA of 3.95.")))
    text, by, warnings = await svc.polish(task="t", draft="Safe draft.", facts=FACTS)
    assert text == "Safe draft." and by == "template" and "rejected" in warnings[0]


def test_guard_rules() -> None:
    assert find_unsupported_claims("I use Python and FastAPI daily.", FACTS) == []
    assert find_unsupported_claims("I am eager to learn Docker.", FACTS) == []
    problems = find_unsupported_claims("Expert in Docker. Improved latency by 40%.", FACTS)
    assert any("Docker" in p for p in problems) and any("40" in p for p in problems)
    assert find_unsupported_claims("My CGPA is 3.62.", FACTS) == []
    assert find_unsupported_claims("I have 3 years of experience.", FACTS)
