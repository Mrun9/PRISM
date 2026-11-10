"""Shared immutable base contract for PRISM."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PrismContract(BaseModel):
    """Immutable, strictly validated base model for all PRISM domain contracts."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )
