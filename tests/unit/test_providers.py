"""Unit tests for PRISM LLM Providers and factory."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import BaseModel

from prism.contracts.assumption import AssumptionCategory
from prism.contracts.product import Persona
from prism.providers import (
    MockLLMProvider,
    NavigatorProvider,
    clean_json_markdown,
    get_provider,
)


class SampleRiskOutput(BaseModel):
    category: AssumptionCategory
    severity_score: float
    description: str


def test_clean_json_markdown():
    # Markdown wrapped with ```json
    wrapped = '```json\n{"key": "value"}\n```'
    assert clean_json_markdown(wrapped) == '{"key": "value"}'

    # Markdown wrapped with plain ```
    wrapped_plain = '```\n{"key": "value"}\n```'
    assert clean_json_markdown(wrapped_plain) == '{"key": "value"}'

    # Already clean JSON
    clean = '{"key": "value"}'
    assert clean_json_markdown(clean) == '{"key": "value"}'

    # Whitespace padding
    padded = '   {"key": "value"}   '
    assert clean_json_markdown(padded) == '{"key": "value"}'


def test_mock_provider_text_and_call_recording():
    provider = MockLLMProvider()
    provider.queue_text("Canned response 1")

    res1 = provider.generate_text("Hello risk model", system_prompt="You are PRISM")
    assert res1 == "Canned response 1"

    # Next call falls back to default generator
    res2 = provider.generate_text("Second prompt")
    assert "Mock response for prompt" in res2

    assert len(provider.calls) == 2
    assert provider.calls[0]["system_prompt"] == "You are PRISM"
    assert provider.calls[0]["prompt"] == "Hello risk model"


@pytest.mark.anyio
async def test_mock_provider_async():
    provider = MockLLMProvider(canned_text="Async text")
    res = await provider.generate_text_async("Async prompt")
    assert res == "Async text"


def test_mock_provider_structured_with_queued_item():
    provider = MockLLMProvider()
    canned = SampleRiskOutput(
        category=AssumptionCategory.USER_BEHAVIOR,
        severity_score=0.85,
        description="Students bypass broken sensor.",
    )
    provider.queue_structured(canned)

    result = provider.generate_structured("Analyze behavior", SampleRiskOutput)
    assert result.category == AssumptionCategory.USER_BEHAVIOR
    assert result.severity_score == 0.85
    assert result.description == "Students bypass broken sensor."
    assert provider.calls[0]["response_model"] == "SampleRiskOutput"


def test_mock_provider_structured_fallback():
    provider = MockLLMProvider()
    persona = provider.generate_structured("Generate persona", Persona)
    assert isinstance(persona, Persona)
    assert persona.id is not None


def test_navigator_provider_text_generation():
    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).startswith(
            ("https://api.navigator.rc.ufl.edu/v1", "https://api.navigator.ai.ufl.edu/v1")
        )
        assert request.headers["authorization"] == "Bearer mock_token"
        body = json.loads(request.content)
        assert body["model"] in ("meta-llama/Llama-3.3-70B-Instruct", "llama-3.3-70b-instruct")
        assert body["messages"][0]["role"] == "user"

        return httpx.Response(
            status_code=200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Simulated risk observation: Wi-Fi dropped in basement.",
                        }
                    }
                ]
            },
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    provider = NavigatorProvider(
        api_key="mock_token",
        client=mock_client,
    )

    out = provider.generate_text("Check laundry sensor reliability")
    assert "Wi-Fi dropped" in out


def test_navigator_provider_structured_generation_with_json_fence():
    def mock_handler(request: httpx.Request) -> httpx.Response:
        content = (
            "```json\n"
            "{\n"
            '  "category": "TRUST_AND_PERCEPTION",\n'
            '  "severity_score": 0.9,\n'
            '  "description": "App state desync causes users to abandon service."\n'
            "}\n"
            "```"
        )
        return httpx.Response(
            status_code=200,
            json={"choices": [{"message": {"role": "assistant", "content": content}}]},
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(mock_handler))
    provider = NavigatorProvider(api_key="test_key", client=mock_client)

    result = provider.generate_structured("Analyze trust", SampleRiskOutput)
    assert result.category == AssumptionCategory.TRUST_AND_PERCEPTION
    assert result.severity_score == 0.9


def test_provider_factory_resolution(monkeypatch):
    monkeypatch.setenv("PRISM_LLM_PROVIDER", "mock")
    p1 = get_provider()
    assert isinstance(p1, MockLLMProvider)

    p2 = get_provider("navigator")
    assert isinstance(p2, NavigatorProvider)

    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        get_provider("invalid_provider")
