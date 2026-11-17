"""Assumption taxonomy and data structures."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import Field, model_validator

from prism.contracts.base import PrismContract


class AssumptionCategory(str, Enum):
    """Core categories of product assumptions subject to post-launch failure."""

    USER_BEHAVIOR = "USER_BEHAVIOR"
    TRUST_AND_PERCEPTION = "TRUST_AND_PERCEPTION"
    OPERATIONS_AND_SCALABILITY = "OPERATIONS_AND_SCALABILITY"
    FUNCTIONALITY_EDGE_CASES = "FUNCTIONALITY_EDGE_CASES"
    PRICING_AND_COMPETITION = "PRICING_AND_COMPETITION"
    USABILITY_AND_ACCESSIBILITY = "USABILITY_AND_ACCESSIBILITY"


class AssumptionPriority(str, Enum):
    """Criticality level of an assumption to product survival."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ValidationStatus(str, Enum):
    """Investigation status of the assumption."""

    UNINVESTIGATED = "UNINVESTIGATED"
    GROUNDED = "GROUNDED"
    VULNERABLE = "VULNERABLE"
    REFUTED = "REFUTED"
    CONTRADICTORY = "CONTRADICTORY"


class Assumption(PrismContract):
    """An explicit or latent belief required for the product to succeed."""

    id: str = Field(min_length=1, description="Unique identifier for the assumption")
    product_id: str = Field(min_length=1, description="ID of the parent product concept")
    category: AssumptionCategory = Field(description="Category of the assumption")
    statement: str = Field(
        min_length=5,
        description="Clear assertion (e.g. 'Students trust the live machine status')",
    )
    criticality: AssumptionPriority = Field(
        default=AssumptionPriority.HIGH,
        description="Priority of testing this assumption",
    )
    status: ValidationStatus = Field(
        default=ValidationStatus.UNINVESTIGATED,
        description="Investigation state",
    )
    related_features: tuple[str, ...] = Field(
        default_factory=tuple,
        description="IDs or names of features that hinge on this assumption",
    )
    source_assumption_ids: tuple[str, ...] = Field(
        default_factory=tuple,
        description="Historical IDs of assumptions merged into this record",
    )
    alternate_statements: tuple[str, ...] = Field(
        default_factory=tuple,
        description="Synonymous statements merged from duplicate candidates",
    )
    confidence_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Model confidence in the assumption validity after investigation",
    )

    @model_validator(mode="before")
    @classmethod
    def _remap_priority(cls, data: Any) -> Any:
        if isinstance(data, dict) and "priority" in data and "criticality" not in data:
            data["criticality"] = data.pop("priority")
        return data

    @property
    def priority(self) -> AssumptionPriority:
        """Alias for criticality to support intuitive prioritization language."""
        return self.criticality
