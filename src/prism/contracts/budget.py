"""Budget enforcement, token estimation, and resource tracking contracts."""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable
from threading import RLock
from typing import Any

from pydantic import ConfigDict, Field

from prism.contracts.base import PrismContract


class BudgetLimits(PrismContract):
    """Configurable operating limits for evidence retrieval and generation."""

    max_search_queries_per_product: int = Field(default=4, ge=1)
    max_candidates_inspected_per_query: int = Field(default=8, ge=1)
    max_pages_fetched_per_product: int = Field(default=6, ge=1)
    max_passages_sent_per_assumption: int = Field(default=3, ge=1)
    max_evidence_tokens_per_call: int = Field(default=1200, ge=100)
    max_cumulative_evidence_tokens_per_product: int = Field(default=8000, ge=500)
    max_reformulated_queries: int = Field(default=1, ge=0)
    max_model_calls: int = Field(default=30, ge=1)
    max_total_model_tokens: int = Field(default=60000, ge=100)
    reserve_completion_tokens: int = Field(default=1500, ge=100)
    model_price_per_1k_input: float = Field(default=0.0, ge=0.0)
    model_price_per_1k_output: float = Field(default=0.0, ge=0.0)
    search_price_per_query: float = Field(default=0.0, ge=0.0)


class BudgetUsage(PrismContract):
    """Cumulative resource consumption across all evaluation and inference stages."""

    model_config = ConfigDict(frozen=False)

    model_calls: int = Field(default=0, ge=0)
    retry_attempts: int = Field(default=0, ge=0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    evidence_tokens: int = Field(default=0, ge=0)
    cumulative_evidence_tokens: int = Field(default=0, ge=0)
    search_queries: int = Field(default=0, ge=0)
    reformulated_queries: int = Field(default=0, ge=0)
    page_fetches: int = Field(default=0, ge=0)
    candidates_inspected: int = Field(default=0, ge=0)
    elapsed_seconds: float = Field(default=0.0, ge=0.0)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    fallback_estimates_used: bool = Field(default=True)


def default_estimate_tokens(text: str) -> int:
    """Zero-dependency heuristic token estimator with character and subword weighting.

    Calibrated against Llama 3 / BPE token boundaries (~3.8 characters per token).
    """
    if not text:
        return 0
    words = re.findall(r"\w+|[^\w\s]", text)
    by_char = math.ceil(len(text) / 3.8)
    return max(1, math.ceil((len(words) + by_char) / 2))


class RunBudget:
    """Thread-safe unified budget coordinator shared across pipeline stages."""

    def __init__(
        self,
        limits: BudgetLimits | None = None,
        tokenizer: Callable[[str], int] | None = None,
    ) -> None:
        self.limits = limits or BudgetLimits()
        self._tokenizer = tokenizer or default_estimate_tokens
        self._is_fallback_tokenizer = tokenizer is None
        self._lock = RLock()
        self._start_time = time.monotonic()
        self.usage = BudgetUsage(fallback_estimates_used=self._is_fallback_tokenizer)
        self.call_records: list[dict[str, Any]] = []

    def estimate_tokens(self, text: str) -> int:
        return self._tokenizer(text)

    def can_search(self, is_reformulation: bool = False) -> bool:
        with self._lock:
            if is_reformulation:
                return (
                    self.usage.search_queries < self.limits.max_search_queries_per_product
                    and self.usage.reformulated_queries < self.limits.max_reformulated_queries
                )
            return self.usage.search_queries < self.limits.max_search_queries_per_product

    def record_search(self, is_reformulation: bool = False, candidates_found: int = 0) -> None:
        with self._lock:
            self.usage.search_queries += 1
            if is_reformulation:
                self.usage.reformulated_queries += 1
            inspected = min(candidates_found, self.limits.max_candidates_inspected_per_query)
            self.usage.candidates_inspected += inspected
            if self.limits.search_price_per_query > 0:
                self.usage.estimated_cost_usd += self.limits.search_price_per_query
            self._update_time()

    def can_fetch_page(self) -> bool:
        with self._lock:
            return self.usage.page_fetches < self.limits.max_pages_fetched_per_product

    def record_page_fetch(self) -> None:
        with self._lock:
            self.usage.page_fetches += 1
            self._update_time()

    def can_call_model(
        self, estimated_prompt_tokens: int = 0, reserve_tokens: int | None = None
    ) -> bool:
        reserve = (
            reserve_tokens if reserve_tokens is not None else self.limits.reserve_completion_tokens
        )
        with self._lock:
            if self.usage.model_calls >= self.limits.max_model_calls:
                return False
            return (
                estimated_prompt_tokens + reserve <= 120_000
                and self.usage.prompt_tokens
                + self.usage.completion_tokens
                + estimated_prompt_tokens
                + reserve
                <= self.limits.max_total_model_tokens
            )

    def can_request_model(
        self, estimated_tokens: int = 0, reserve_tokens: int | None = None
    ) -> bool:
        """Alias for can_call_model."""
        return self.can_call_model(estimated_tokens, reserve_tokens)

    def record_call(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        evidence_tokens: int = 0,
        is_retry: bool = False,
        stage: str = "generation",
        actual_usage: dict[str, int] | None = None,
    ) -> None:
        """Alias for record_model_call."""
        self.record_model_call(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            evidence_tokens=evidence_tokens,
            is_retry=is_retry,
            stage=stage,
            actual_usage=actual_usage,
        )

    def can_add_evidence_tokens(self, tokens: int) -> bool:
        with self._lock:
            return (
                self.usage.cumulative_evidence_tokens + tokens
                <= self.limits.max_cumulative_evidence_tokens_per_product
            )

    def record_model_call(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        evidence_tokens: int = 0,
        is_retry: bool = False,
        stage: str = "generation",
        actual_usage: dict[str, int] | None = None,
    ) -> None:
        with self._lock:
            self.usage.model_calls += 1
            if is_retry:
                self.usage.retry_attempts += 1

            if actual_usage:
                p_tok = actual_usage.get("prompt_tokens", prompt_tokens)
                c_tok = actual_usage.get("completion_tokens", completion_tokens)
                self.usage.fallback_estimates_used = False
            else:
                p_tok = prompt_tokens
                c_tok = completion_tokens

            self.usage.prompt_tokens += p_tok
            self.usage.completion_tokens += c_tok
            self.usage.evidence_tokens += evidence_tokens
            self.usage.cumulative_evidence_tokens += evidence_tokens

            cost = (p_tok / 1000.0) * self.limits.model_price_per_1k_input + (
                c_tok / 1000.0
            ) * self.limits.model_price_per_1k_output
            self.usage.estimated_cost_usd += cost
            self._update_time()

            self.call_records.append(
                {
                    "stage": stage,
                    "is_retry": is_retry,
                    "prompt_tokens": p_tok,
                    "completion_tokens": c_tok,
                    "evidence_tokens": evidence_tokens,
                    "cost_usd": cost,
                    "cumulative_tokens": self.usage.prompt_tokens + self.usage.completion_tokens,
                }
            )

    def _update_time(self) -> None:
        self.usage.elapsed_seconds = round(time.monotonic() - self._start_time, 3)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._update_time()
            return {
                "limits": self.limits.model_dump(mode="json"),
                "usage": self.usage.model_dump(mode="json"),
                "call_count": len(self.call_records),
            }


class BudgetExceeded(RuntimeError):
    """A request was refused before spending additional resources."""
