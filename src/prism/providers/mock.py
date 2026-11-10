"""Deterministic Mock LLM Provider for offline testing and fast BDD execution."""

from __future__ import annotations

from enum import Enum
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from prism.providers.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class MockLLMProvider(BaseLLMProvider):
    """Deterministic mock provider that avoids API calls and returns predefined or fallback objects."""

    def __init__(
        self,
        canned_text: list[str] | str | None = None,
        canned_structured: list[BaseModel] | BaseModel | None = None,
    ) -> None:
        self.calls: list[dict[str, Any]] = []

        if isinstance(canned_text, str):
            self._text_queue: list[str] = [canned_text]
        elif isinstance(canned_text, list):
            self._text_queue = list(canned_text)
        else:
            self._text_queue = []

        if isinstance(canned_structured, BaseModel):
            self._structured_queue: list[BaseModel] = [canned_structured]
        elif isinstance(canned_structured, list):
            self._structured_queue = list(canned_structured)
        else:
            self._structured_queue = []

    def queue_text(self, text: str) -> None:
        """Enqueue a canned text response."""
        self._text_queue.append(text)

    def queue_structured(self, item: BaseModel) -> None:
        """Enqueue a canned structured Pydantic object."""
        self._structured_queue.append(item)

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        self.calls.append(
            {
                "method": "generate_text",
                "prompt": prompt,
                "system_prompt": system_prompt,
                "model": model,
                "temperature": temperature,
                "kwargs": kwargs,
            }
        )
        if self._text_queue:
            return self._text_queue.pop(0)
        return f"Mock response for prompt: {prompt[:30]}..."

    async def generate_text_async(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        return self.generate_text(
            prompt=prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            **kwargs,
        )

    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        self.calls.append(
            {
                "method": "generate_structured",
                "prompt": prompt,
                "response_model": response_model.__name__,
                "system_prompt": system_prompt,
                "model": model,
                "temperature": temperature,
                "kwargs": kwargs,
            }
        )
        if self._structured_queue:
            item = self._structured_queue.pop(0)
            if isinstance(item, response_model):
                return item
            if isinstance(item, dict):
                return response_model.model_validate(item)

        # Attempt to instantiate with default fields or empty dict
        try:
            return response_model.model_validate({})
        except (ValidationError, TypeError):
            # Fallback constructing a minimal model with dummy values if possible
            fields: dict[str, Any] = {}
            for field_name, field_info in response_model.model_fields.items():
                if field_info.is_required():
                    ann_type = field_info.annotation
                    if isinstance(ann_type, type) and issubclass(ann_type, Enum):
                        fields[field_name] = next(iter(ann_type))
                    elif ann_type is bool or "bool" in str(ann_type):
                        fields[field_name] = False
                    elif ann_type is float or "float" in str(ann_type):
                        fields[field_name] = 0.5
                    elif ann_type is int or "int" in str(ann_type):
                        fields[field_name] = 1
                    elif "list" in str(ann_type):
                        fields[field_name] = []
                    elif "dict" in str(ann_type):
                        fields[field_name] = {}
                    elif "str" in str(ann_type):
                        fields[field_name] = f"mock_{field_name}"
                    else:
                        fields[field_name] = None
                else:
                    fields[field_name] = field_info.default
            return response_model.model_validate(fields)

    async def generate_structured_async(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        return self.generate_structured(
            prompt=prompt,
            response_model=response_model,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            **kwargs,
        )
