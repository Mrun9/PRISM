"""Branching failure scenarios and tree exploration contracts."""

from __future__ import annotations

from enum import Enum

from pydantic import Field

from prism.contracts.base import PrismContract


class TerminalOutcome(str, Enum):
    """How the failure trajectory culminates."""

    USER_CHURN_OR_DISUSE = "USER_CHURN_OR_DISUSE"
    TRUST_EROSION = "TRUST_EROSION"
    PRODUCT_BACKFIRE = "PRODUCT_BACKFIRE"
    OPERATIONAL_BOTTLENECK = "OPERATIONAL_BOTTLENECK"
    FINANCIAL_LOSS = "FINANCIAL_LOSS"
    SAFETY_OR_COMPLIANCE_INCIDENT = "SAFETY_OR_COMPLIANCE_INCIDENT"


class FailureStep(PrismContract):
    """An individual transition or event in a compounding failure chain."""

    step_number: int = Field(ge=1, description="Order in the compounding sequence")
    event_description: str = Field(
        min_length=1, description="What occurs (e.g. 'Student arrives at laundry room')"
    )
    actor: str = Field(min_length=1, description="Actor initiating or affected by the event")
    direct_consequence: str = Field(
        min_length=1, description="Immediate observable effect (e.g. 'Machine is in use')"
    )
    emotional_or_friction_impact: str = Field(
        min_length=1,
        description="User psychological or operational reaction (e.g. 'User feels frustrated and misled')",
    )
    supporting_passage_ids: tuple[str, ...] = Field(
        default_factory=tuple,
        description="IDs of SelectedPassage items that support this specific step",
    )


class FailureTrajectory(PrismContract):
    """A multi-step branching pathway showing how an initial flaw compounds into a critical risk."""

    id: str = Field(min_length=1, description="Unique identifier for the trajectory")
    trigger_assumption_id: str = Field(
        min_length=1, description="ID of the flawed assumption that triggers this cascade"
    )
    title: str = Field(
        min_length=1,
        description="Concise scenario title (e.g. 'Stale Machine Status Trust Cascade')",
    )
    steps: tuple[FailureStep, ...] = Field(description="Sequential compounding steps")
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
    supporting_evidence_ids: tuple[str, ...] = Field(
        default_factory=tuple,
        description="IDs of EvidenceItems that validate the realism of this trajectory",
    )

    def model_post_init(self, context: object, /) -> None:
        if not self.supporting_evidence_ids and self.steps:
            passage_ids = tuple(
                dict.fromkeys(pid for s in self.steps for pid in s.supporting_passage_ids if pid)
            )
            if passage_ids:
                object.__setattr__(self, "supporting_evidence_ids", passage_ids)


class ScenarioTree(PrismContract):
    """A container representing the explored tree of failure branches."""

    root_product_id: str = Field(min_length=1, description="ID of the product evaluated")
    trajectories: tuple[FailureTrajectory, ...] = Field(
        default_factory=tuple,
        description="Discovered and validated failure trajectories",
    )
    total_branches_explored: int = Field(
        default=0,
        ge=0,
        description="Count of exploratory paths evaluated by LATS",
    )
