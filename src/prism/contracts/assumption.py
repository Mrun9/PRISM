"""Assumption taxonomy and data structures."""

from enum import Enum

from pydantic import BaseModel, Field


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


class Assumption(BaseModel):
    """An explicit or latent belief required for the product to succeed."""

    id: str = Field(description="Unique identifier for the assumption")
    product_id: str = Field(description="ID of the parent product concept")
    category: AssumptionCategory = Field(description="Category of the assumption")
    statement: str = Field(
        description="Clear assertion (e.g. 'Students trust the live machine status')"
    )
    criticality: AssumptionPriority = Field(
        default=AssumptionPriority.HIGH,
        description="Priority of testing this assumption",
    )
    status: ValidationStatus = Field(
        default=ValidationStatus.UNINVESTIGATED,
        description="Investigation state",
    )
    related_features: list[str] = Field(
        default_factory=list,
        description="IDs or names of features that hinge on this assumption",
    )
    confidence_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Model confidence in the assumption validity after investigation",
    )
