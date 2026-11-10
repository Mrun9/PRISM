"""Abstract Base Classes and utilities for LLM Providers in PRISM."""

from __future__ import annotations

import abc
import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def clean_json_markdown(text: str) -> str:
    """Extract raw JSON string from LLM output that may be wrapped in Markdown code blocks."""
    trimmed = text.strip()
    # Match ```json ... ``` or ``` ... ```
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", trimmed, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return trimmed


class BaseLLMProvider(abc.ABC):
    """Abstract interface for LLM backends (UF NaviGator, Mock, etc.)."""

    @abc.abstractmethod
    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        """Generate a raw text completion synchronously."""
        raise NotImplementedError

    @abc.abstractmethod
    async def generate_text_async(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        """Generate a raw text completion asynchronously."""
        raise NotImplementedError

    @abc.abstractmethod
    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        """Generate a completion and validate it against a Pydantic contract synchronously."""
        raise NotImplementedError

    @abc.abstractmethod
    async def generate_structured_async(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        """Generate a completion and validate it against a Pydantic contract asynchronously."""
        raise NotImplementedError

    @staticmethod
    def build_structured_prompt(prompt: str, response_model: type[T]) -> str:
        """Append JSON schema instructions to prompt to enforce strict contract generation."""
        schema_str = json.dumps(response_model.model_json_schema(), indent=2)
        instruction = (
            f"\n\nCRITICAL INSTRUCTION: You MUST return ONLY a valid, parseable JSON object matching "
            f"the schema below. Do not wrap in markdown or add conversational preamble.\n"
            f"JSON Schema:\n{schema_str}"
        )
        return prompt + instruction
