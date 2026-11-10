"""Synthesis and Stress-Test Report contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum

from pydantic import AwareDatetime, Field

from prism.contracts.assumption import Assumption
from prism.contracts.base import PrismContract
from prism.contracts.evidence import EvidenceItem
from prism.contracts.scenario import FailureTrajectory


class ExperimentType(str, Enum):
    """Methodology for validating an unproven assumption pre-launch."""

    PILOT_PROTOTYPE = "PILOT_PROTOTYPE"
    WIZARD_OF_OZ = "WIZARD_OF_OZ"
    SHADOW_RUN = "SHADOW_RUN"
    INTERVIEW_OR_SURVEY = "INTERVIEW_OR_SURVEY"
    SMOKE_TEST = "SMOKE_TEST"


class ValidationExperiment(PrismContract):
    """A targeted low-cost test designed to stress-test a critical assumption before release."""

    id: str = Field(min_length=1, description="Unique experiment ID")
    target_assumption_id: str = Field(min_length=1, description="Assumption being tested")
    title: str = Field(min_length=1, description="Short title of the proposed test")
    experiment_type: ExperimentType = Field(description="Method of validation")
    setup_description: str = Field(
        min_length=1, description="Concrete instructions on how to run this experiment"
    )
    duration_days: int = Field(ge=1, description="Estimated duration in days")
    cost_estimate: str = Field(
        min_length=1, description="Estimated cost/effort (e.g. 'Low (< $100)', 'Zero')"
    )
    success_threshold: str = Field(
        min_length=1,
        description="Threshold needed to proceed (e.g. '>90% status accuracy over 7 days')",
    )


class RiskToValidate(PrismContract):
    """A quantified, stress-tested risk question derived from failure trajectories."""

    id: str = Field(min_length=1, description="Unique risk ID")
    title: str = Field(min_length=1, description="Core risk name")
    question_to_validate: str = Field(
        min_length=1,
        description="Pivotal inquiry (e.g. 'How accurate must machine availability be for students to keep trusting the app?')",
    )
    associated_trajectory_id: str = Field(
        min_length=1, description="The underlying failure trajectory"
    )
    critical_metric: str = Field(
        min_length=1, description="Key metric to monitor (e.g. 'Availability accuracy delta')"
    )
    recommended_experiment: ValidationExperiment | None = Field(
        default=None,
        description="Suggested experiment to validate before launch",
    )


class StressTestReport(PrismContract):
    """The complete executive output artifact of the PRISM system."""

    product_id: str = Field(min_length=1, description="ID of the analyzed product")
    product_name: str = Field(min_length=1, description="Name of the analyzed product")
    generated_at: AwareDatetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Timezone-aware timestamp of report generation",
    )
    executive_summary: str = Field(
        min_length=1, description="High-level overview of vulnerabilities discovered"
    )
    assumptions_evaluated: tuple[Assumption, ...] = Field(
        default_factory=tuple,
        description="Assumptions extracted and stress-tested",
    )
    evidence_gathered: tuple[EvidenceItem, ...] = Field(
        default_factory=tuple,
        description="Curated evidence supporting or refuting claims",
    )
    failure_trajectories: tuple[FailureTrajectory, ...] = Field(
        default_factory=tuple,
        description="Discovered multi-step failure scenarios",
    )
    risks_to_validate: tuple[RiskToValidate, ...] = Field(
        default_factory=tuple,
        description="Quantified boundary questions paired with experiments",
    )
    grounding_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Proportion of claims substantiated by empirical evidence",
    )
