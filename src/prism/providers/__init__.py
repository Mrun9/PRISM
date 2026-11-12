"""PRISM LLM Providers package and factory."""

from __future__ import annotations

import os

from prism.providers.base import BaseLLMProvider, clean_json_markdown
from prism.providers.mock import MissingMockResponseError, MockLLMProvider
from prism.providers.navigator import NavigatorProvider

__all__ = [
    "BaseLLMProvider",
    "MissingMockResponseError",
    "MockLLMProvider",
    "NavigatorProvider",
    "clean_json_markdown",
    "get_provider",
]


def get_provider(provider_type: str | None = None, **kwargs) -> BaseLLMProvider:
    """Factory to instantiate the configured LLM provider.

    Resolution order:
    1. Explicit provider_type argument
    2. PRISM_LLM_PROVIDER environment variable
    3. Default to "navigator"
    """
    selected = (provider_type or os.getenv("PRISM_LLM_PROVIDER") or "navigator").lower()

    if selected == "mock":
        return MockLLMProvider(**kwargs)
    elif selected == "navigator":
        return NavigatorProvider(**kwargs)
    else:
        raise ValueError(
            f"Unsupported LLM provider '{selected}'. Supported options are 'navigator' and 'mock'."
        )
