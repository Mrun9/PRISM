"""Product and Persona contracts."""

from pydantic import BaseModel, Field


class FeatureSpec(BaseModel):
    """Specification of an individual product feature or capability."""

    id: str = Field(description="Unique identifier for the feature")
    name: str = Field(description="Feature name")
    description: str = Field(description="Description of what the feature does")
    critical_dependencies: list[str] = Field(
        default_factory=list,
        description="External systems, sensors, APIs, or behaviors the feature relies on",
    )


class Persona(BaseModel):
    """Target user persona representation."""

    id: str = Field(description="Unique identifier for the persona")
    name: str = Field(description="Persona name or demographic title")
    role_or_context: str = Field(description="User environment and context of usage")
    friction_tolerance: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Tolerance for friction/errors before abandoning (0.0 = zero tolerance, 1.0 = highly tolerant)",
    )
    behavioral_tendencies: list[str] = Field(
        default_factory=list,
        description="Key habits, biases, and common behavioral defaults",
    )


class ProductIdea(BaseModel):
    """The root input product concept to be stress-tested."""

    id: str = Field(description="Unique identifier for the product concept")
    name: str = Field(description="Name of the product idea")
    one_liner: str = Field(description="High-level pitch or summary")
    description: str = Field(description="Detailed description of the product concept")
    target_personas: list[Persona] = Field(
        default_factory=list,
        description="Primary personas targeted by this product",
    )
    features: list[FeatureSpec] = Field(
        default_factory=list,
        description="List of key features",
    )
    operational_context: str | None = Field(
        default=None,
        description="Environment, deployment scale, pricing model, or operating parameters",
    )
