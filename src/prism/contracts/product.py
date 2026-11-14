"""Product and Persona contracts."""

from __future__ import annotations

from pydantic import Field

from prism.contracts.base import PrismContract


class FeatureSpec(PrismContract):
    """Specification of an individual product feature or capability."""

    id: str = Field(min_length=1, description="Unique identifier for the feature")
    name: str = Field(min_length=1, description="Feature name")
    description: str = Field(min_length=1, description="Description of what the feature does")
    critical_dependencies: tuple[str, ...] = Field(
        default_factory=tuple,
        description="External systems, sensors, APIs, or behaviors the feature relies on",
    )


class Persona(PrismContract):
    """Target user persona representation."""

    id: str = Field(min_length=1, description="Unique identifier for the persona")
    name: str = Field(min_length=1, description="Persona name or demographic title")
    role_or_context: str = Field(min_length=1, description="User environment and context of usage")
    friction_tolerance: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Tolerance for friction/errors before abandoning (0.0 = zero tolerance, 1.0 = highly tolerant)",
    )
    behavioral_tendencies: tuple[str, ...] = Field(
        default_factory=tuple,
        description="Key habits, biases, and common behavioral defaults",
    )


MAX_TARGET_PERSONAS: int = 10


class ProductIdea(PrismContract):
    """The root input product concept to be stress-tested."""

    id: str = Field(min_length=1, description="Unique identifier for the product concept")
    name: str = Field(min_length=1, description="Name of the product idea")
    one_liner: str = Field(min_length=1, description="High-level pitch or summary")
    description: str = Field(
        min_length=1, description="Detailed description of the product concept"
    )
    target_personas: tuple[Persona, ...] = Field(
        default_factory=tuple,
        max_length=MAX_TARGET_PERSONAS,
        description=f"Primary personas targeted by this product (maximum {MAX_TARGET_PERSONAS})",
    )
    features: tuple[FeatureSpec, ...] = Field(
        default_factory=tuple,
        description="List of key features",
    )
    operational_context: str | None = Field(
        default=None,
        description="Environment, deployment scale, pricing model, or operating parameters",
    )
