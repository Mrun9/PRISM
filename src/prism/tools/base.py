"""Base interface for PRISM tools used by investigator agents."""

from __future__ import annotations

import abc
from typing import Any


class BaseTool(abc.ABC):
    """Abstract base class for all tools in PRISM."""

    id: str
    name: str
    description: str
    category: str = "general"

    @abc.abstractmethod
    def execute(self, **kwargs: Any) -> Any:
        """Execute the tool synchronously."""
        raise NotImplementedError

    async def execute_async(self, **kwargs: Any) -> Any:
        """Execute the tool asynchronously (defaults to delegating to synchronous execute)."""
        return self.execute(**kwargs)
