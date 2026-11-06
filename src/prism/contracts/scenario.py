"""Branching failure scenarios and tree exploration contracts."""

from enum import Enum

from pydantic import BaseModel, Field


class TerminalOutcome(str, Enum):
    """How the failure trajectory culminates."""

    USER_CHURN_OR_DISUSE = "USER_CHURN_OR_DISUSE"
    TRUST_EROSION = "TRUST_EROSION"
    PRODUCT_BACKFIRE = "PRODUCT_BACKFIRE"
    OPERATIONAL_BOTTLENECK = "OPERATIONAL_BOTTLENECK"
    FINANCIAL_LOSS = "FINANCIAL_LOSS"
    SAFETY_OR_COMPLIANCE_INCIDENT = "SAFETY_OR_COMPLIANCE_INCIDENT"


class FailureStep(BaseModel):
    """An individual transition or event in a compounding failure chain."""

    step_number: int = Field(ge=1, description="Order in the compounding sequence")
    event_description: str = Field(
        description="What occurs (e.g. 'Student arrives at laundry room')"
    )
    actor: str = Field(description="Actor initiating or affected by the event")
    direct_consequence: str = Field(
        description="Immediate observable effect (e.g. 'Machine is in use')"
    )
    emotional_or_friction_impact: str = Field(
        description="User psychological or operational reaction (e.g. 'User feels frustrated and misled')"
    )


class FailureTrajectory(BaseModel):
    """A multi-step branching pathway showing how an initial flaw compounds into a critical risk."""

    id: str = Field(description="Unique identifier for the trajectory")
    trigger_assumption_id: str = Field(
        description="ID of the flawed assumption that triggers this cascade"
    )
    title: str = Field(
        description="Concise scenario title (e.g. 'Stale Machine Status Trust Cascade')"
    )
    steps: list[FailureStep] = Field(description="Sequential compounding steps")
    terminal_outcome: TerminalOutcome = Field(description="The fatal consequence of the trajectory")
    severity: float = Field(
        ge=0.0,
        le=1.0,
        description="Severity of this outcome (1.0 = catastrophic, 0.1 = minor annoyance)",
    )
    plausibility_score: float = Field(
        ge=0.0,
        le=1.0,
        description="Estimated probability/plausibility based on evidence",
    )
    supporting_evidence_ids: list[str] = Field(
        default_factory=list,
        description="IDs of EvidenceItems that validate the realism of this trajectory",
    )


class ScenarioTree(BaseModel):
    """A container representing the explored tree of failure branches."""

    root_product_id: str = Field(description="ID of the product evaluated")
    trajectories: list[FailureTrajectory] = Field(
        default_factory=list,
        description="Discovered and validated failure trajectories",
    )
    total_branches_explored: int = Field(
        default=0,
        ge=0,
        description="Count of exploratory paths evaluated by LATS",
    )
