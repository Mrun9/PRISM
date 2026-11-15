"""Request admission for benchmark stages, including NaviGator transport retries."""

from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel

from prism.contracts.budget import BudgetExceeded, RunBudget
from prism.providers.base import BaseLLMProvider
from prism.providers.navigator import NavigatorProvider

T = TypeVar("T", bound=BaseModel)


def reserve_request(
    budget: RunBudget, prompt: str, evidence_tokens: int = 0, retry: bool = False
) -> int:
    with budget._lock:
        tokens = budget.estimate_tokens(prompt)
        if not budget.can_call_model(tokens):
            raise BudgetExceeded("Model request budget exhausted")
        if (
            evidence_tokens > budget.limits.max_evidence_tokens_per_call
            or not budget.can_add_evidence_tokens(evidence_tokens)
        ):
            raise BudgetExceeded("Evidence token budget exhausted")
        completion = budget.limits.reserve_completion_tokens
        budget.record_model_call(
            tokens, completion, evidence_tokens, is_retry=retry, stage="request_reserved"
        )
        return completion


class BudgetedProvider(BaseLLMProvider):
    budget_managed = True

    def __init__(self, delegate: BaseLLMProvider, budget: RunBudget):
        self.delegate: BaseLLMProvider = (
            delegate.delegate if isinstance(delegate, BudgetedProvider) else delegate
        )
        self.budget = budget

    def _prepare(
        self, prompt: str, system_prompt: str | None, kwargs: dict[str, Any]
    ) -> dict[str, Any]:
        evidence = int(kwargs.pop("_evidence_tokens", 0))
        if isinstance(self.delegate, NavigatorProvider):
            self.delegate.budget = self.budget
            self.delegate.evidence_tokens = evidence
        else:
            reserve_request(self.budget, (system_prompt or "") + prompt, evidence)
        kwargs["max_tokens"] = min(
            int(kwargs.get("max_tokens", self.budget.limits.reserve_completion_tokens)),
            self.budget.limits.reserve_completion_tokens,
        )
        return kwargs

    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        kwargs.update(model=model, temperature=temperature)
        kwargs = self._prepare(
            self.build_structured_prompt(prompt, response_model), system_prompt, kwargs
        )
        return self.delegate.generate_structured(
            prompt=prompt, response_model=response_model, system_prompt=system_prompt, **kwargs
        )

    async def generate_structured_async(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        **kwargs: Any,
    ) -> T:
        kwargs.update(model=model, temperature=temperature)
        kwargs = self._prepare(
            self.build_structured_prompt(prompt, response_model), system_prompt, kwargs
        )
        return await self.delegate.generate_structured_async(
            prompt=prompt, response_model=response_model, system_prompt=system_prompt, **kwargs
        )

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        kwargs.update(model=model, temperature=temperature)
        kwargs = self._prepare(prompt, system_prompt, kwargs)
        return self.delegate.generate_text(prompt=prompt, system_prompt=system_prompt, **kwargs)

    async def generate_text_async(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        kwargs.update(model=model, temperature=temperature)
        kwargs = self._prepare(prompt, system_prompt, kwargs)
        return await self.delegate.generate_text_async(
            prompt=prompt, system_prompt=system_prompt, **kwargs
        )
