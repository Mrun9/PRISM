"""UF AI NaviGator Provider using lightweight REST HTTP requests via httpx."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import time
from pathlib import Path
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, Field, ValidationError

from prism.providers.base import BaseLLMProvider, clean_json_markdown

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_BASE_URL = "https://api.navigator.rc.ufl.edu/v1"
DEFAULT_MODEL = "meta-llama/Llama-3.3-70B-Instruct"


def _load_env_fallback() -> None:
    """Load environment variables from project root .env if present."""
    root = Path(__file__).resolve().parents[3]
    for candidate in (root / ".env", Path.cwd() / ".env"):
        if candidate.is_file():
            try:
                with open(candidate, encoding="utf-8") as f:
                    for line in f:
                        stripped = line.strip()
                        if not stripped or stripped.startswith("#") or "=" not in stripped:
                            continue
                        key, _, val = stripped.partition("=")
                        key = key.strip()
                        val = val.strip().strip("'\"")
                        if key and key not in os.environ:
                            os.environ[key] = val
                break
            except OSError:
                pass


class ChatMessage(BaseModel):
    """Pydantic representation of an LLM response message."""

    role: str = "assistant"
    content: str


class ChatChoice(BaseModel):
    """Single completion choice in API envelope."""

    message: ChatMessage


class ChatCompletion(BaseModel):
    """Validated OpenAI-compatible completion response envelope."""

    choices: list[ChatChoice] = Field(min_length=1)


class NavigatorProvider(BaseLLMProvider):
    """UF AI NaviGator Provider supporting Llama 3.3, Claude, Gemini, and open models."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_model: str | None = None,
        timeout: float = 60.0,
        max_network_retries: int = 3,
        client: httpx.Client | None = None,
        async_client: httpx.AsyncClient | None = None,
    ) -> None:
        if api_key is None:
            _load_env_fallback()
        raw_key = api_key or os.getenv("UF_NAVIGATOR_API_KEY") or ""
        self.api_key = raw_key.strip().strip("'\"")
        self.base_url = (base_url or os.getenv("UF_NAVIGATOR_BASE_URL") or DEFAULT_BASE_URL).rstrip(
            "/"
        )
        self.default_model = (
            default_model or os.getenv("UF_NAVIGATOR_DEFAULT_MODEL") or DEFAULT_MODEL
        )
        self.budget: Any = None
        self.evidence_tokens = 0
        self.timeout = timeout
        self.max_network_retries = max_network_retries

        self._client = client or httpx.Client(timeout=self.timeout)
        self._async_client = async_client or httpx.AsyncClient(timeout=self.timeout)
        self._owns_client = client is None
        self._owns_async_client = async_client is None

        if not self.api_key:
            logger.warning(
                "UF_NAVIGATOR_API_KEY is not set. Live requests to UF NaviGator will fail with 401 Unauthorized."
            )

    def _get_headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "PRISM-Risk-Agent/1.0",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _prepare_payload(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        return {
            "model": model or self.default_model,
            "messages": messages,
            "temperature": temperature,
            **kwargs,
        }

    def _compute_backoff_delay(self, attempt: int, response: httpx.Response | None) -> float:
        """Calculate retry delay honoring Retry-After or applying exponential backoff with jitter."""
        if response is not None and "retry-after" in response.headers:
            try:
                return float(response.headers["retry-after"])
            except ValueError:
                pass
        base_delay = 2**attempt
        jitter = random.uniform(0.1, 0.5)
        return base_delay + jitter

    def _post_with_retry_sync(self, url: str, payload: dict[str, Any]) -> str:
        """Execute HTTP POST with bounded retries on transient network and server errors."""
        last_error: Exception | None = None
        payload = dict(payload)
        structured_retry = bool(payload.pop("_budget_retry", False))

        for attempt in range(self.max_network_retries + 1):
            response: httpx.Response | None = None
            if self.budget is not None:
                from prism.providers.budgeted import reserve_request

                reserve_request(
                    self.budget,
                    json.dumps(payload),
                    self.evidence_tokens,
                    retry=attempt > 0 or structured_retry,
                )
            try:
                response = self._client.post(
                    url, json=payload, headers=self._get_headers(), timeout=self.timeout
                )
                if response.status_code in (429, 502, 503, 504):
                    response.raise_for_status()
                response.raise_for_status()

                data = response.json()
                envelope = ChatCompletion.model_validate(data)
                return envelope.choices[0].message.content

            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpx.HTTPStatusError,
                json.JSONDecodeError,
                ValidationError,
            ) as err:
                last_error = err
                # Permanent client errors (400, 401, 403, 404) should not retry
                if isinstance(err, httpx.HTTPStatusError) and err.response.status_code in (
                    400,
                    401,
                    403,
                    404,
                ):
                    raise

                if attempt < self.max_network_retries:
                    delay = self._compute_backoff_delay(attempt, response)
                    logger.warning(
                        "NaviGator request failed on attempt %d: %s. Retrying in %.2fs...",
                        attempt + 1,
                        err,
                        delay,
                    )
                    time.sleep(delay)

        raise last_error or RuntimeError("NaviGator request failed unexpectedly.")

    async def _post_with_retry_async(self, url: str, payload: dict[str, Any]) -> str:
        """Asynchronously execute HTTP POST with bounded retries on transient errors."""
        last_error: Exception | None = None
        payload = dict(payload)
        structured_retry = bool(payload.pop("_budget_retry", False))

        for attempt in range(self.max_network_retries + 1):
            response: httpx.Response | None = None
            if self.budget is not None:
                from prism.providers.budgeted import reserve_request

                reserve_request(
                    self.budget,
                    json.dumps(payload),
                    self.evidence_tokens,
                    retry=attempt > 0 or structured_retry,
                )
            try:
                response = await self._async_client.post(
                    url, json=payload, headers=self._get_headers(), timeout=self.timeout
                )
                if response.status_code in (429, 502, 503, 504):
                    response.raise_for_status()
                response.raise_for_status()

                data = response.json()
                envelope = ChatCompletion.model_validate(data)
                return envelope.choices[0].message.content

            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpx.HTTPStatusError,
                json.JSONDecodeError,
                ValidationError,
            ) as err:
                last_error = err
                if isinstance(err, httpx.HTTPStatusError) and err.response.status_code in (
                    400,
                    401,
                    403,
                    404,
                ):
                    raise

                if attempt < self.max_network_retries:
                    delay = self._compute_backoff_delay(attempt, response)
                    logger.warning(
                        "Async NaviGator request failed on attempt %d: %s. Retrying in %.2fs...",
                        attempt + 1,
                        err,
                        delay,
                    )
                    await asyncio.sleep(delay)

        raise last_error or RuntimeError("NaviGator async request failed unexpectedly.")

    def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        payload = self._prepare_payload(
            prompt=prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            **kwargs,
        )
        url = f"{self.base_url}/chat/completions"
        return self._post_with_retry_sync(url, payload)

    async def generate_text_async(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        payload = self._prepare_payload(
            prompt=prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=temperature,
            **kwargs,
        )
        url = f"{self.base_url}/chat/completions"
        return await self._post_with_retry_async(url, payload)

    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        max_retries: int = 2,
        **kwargs: Any,
    ) -> T:
        augmented_prompt = self.build_structured_prompt(prompt, response_model)
        current_prompt = augmented_prompt
        last_error: Exception | None = None

        for attempt in range(max_retries + 1):
            if self.budget is not None:
                kwargs["_budget_retry"] = attempt > 0
            raw_text = self.generate_text(
                prompt=current_prompt,
                system_prompt=system_prompt,
                model=model,
                temperature=temperature,
                **kwargs,
            )
            cleaned = clean_json_markdown(raw_text)
            try:
                return response_model.model_validate_json(cleaned)
            except (json.JSONDecodeError, ValidationError) as err:
                last_error = err
                logger.warning(
                    "Structured validation failed on attempt %d: %s. Raw output: %s",
                    attempt + 1,
                    err,
                    raw_text[:200],
                )
                if attempt < max_retries:
                    current_prompt = (
                        f"{augmented_prompt}\n\n"
                        f"Previous attempt generated invalid JSON: {err}\n"
                        f"Please fix the formatting and return valid JSON only."
                    )

        raise ValueError(
            f"Failed to generate structured data for {response_model.__name__} after {max_retries + 1} attempts: {last_error}"
        )

    async def generate_structured_async(
        self,
        prompt: str,
        response_model: type[T],
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float = 0.2,
        max_retries: int = 2,
        **kwargs: Any,
    ) -> T:
        augmented_prompt = self.build_structured_prompt(prompt, response_model)
        current_prompt = augmented_prompt
        last_error: Exception | None = None

        for attempt in range(max_retries + 1):
            if self.budget is not None:
                kwargs["_budget_retry"] = attempt > 0
            raw_text = await self.generate_text_async(
                prompt=current_prompt,
                system_prompt=system_prompt,
                model=model,
                temperature=temperature,
                **kwargs,
            )
            cleaned = clean_json_markdown(raw_text)
            try:
                return response_model.model_validate_json(cleaned)
            except (json.JSONDecodeError, ValidationError) as err:
                last_error = err
                logger.warning(
                    "Structured validation failed on async attempt %d: %s",
                    attempt + 1,
                    err,
                )
                if attempt < max_retries:
                    current_prompt = (
                        f"{augmented_prompt}\n\n"
                        f"Previous attempt generated invalid JSON: {err}\n"
                        f"Please fix the formatting and return valid JSON only."
                    )

        raise ValueError(
            f"Failed to generate structured data for {response_model.__name__} after {max_retries + 1} attempts: {last_error}"
        )

    def close(self) -> None:
        """Close synchronous HTTP client if owned."""
        if self._owns_client and self._client:
            self._client.close()

    async def aclose(self) -> None:
        """Close asynchronous HTTP client if owned."""
        if self._owns_async_client and self._async_client:
            await self._async_client.aclose()
