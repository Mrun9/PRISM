"""UF AI NaviGator Provider using lightweight REST HTTP requests via httpx."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from prism.providers.base import BaseLLMProvider, clean_json_markdown

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

DEFAULT_BASE_URL = "https://api.navigator.rc.ufl.edu/v1"
DEFAULT_MODEL = "meta-llama/Llama-3.3-70B-Instruct"


class NavigatorProvider(BaseLLMProvider):
    """UF AI NaviGator Provider supporting Llama 3.3, Claude, Gemini, and open models."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_model: str | None = None,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
        async_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("UF_NAVIGATOR_API_KEY", "")
        self.base_url = (base_url or os.getenv("UF_NAVIGATOR_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")
        self.default_model = (
            default_model or os.getenv("UF_NAVIGATOR_DEFAULT_MODEL", DEFAULT_MODEL)
        )
        self.timeout = timeout
        self._client = client
        self._async_client = async_client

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

        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "temperature": temperature,
            **kwargs,
        }
        return payload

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

        if self._client:
            resp = self._client.post(url, json=payload, headers=self._get_headers(), timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        else:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(url, json=payload, headers=self._get_headers())
                resp.raise_for_status()
                data = resp.json()

        return str(data["choices"][0]["message"]["content"])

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

        if self._async_client:
            resp = await self._async_client.post(
                url, json=payload, headers=self._get_headers(), timeout=self.timeout
            )
            resp.raise_for_status()
            data = resp.json()
        else:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, json=payload, headers=self._get_headers())
                resp.raise_for_status()
                data = resp.json()

        return str(data["choices"][0]["message"]["content"])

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
