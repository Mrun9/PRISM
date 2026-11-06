"""Synthesis and Stress-Test Report contracts."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from prism.contracts.assumption import Assumption
from prism.contracts.evidence import EvidenceItem
from prism.contracts.scenario import FailureTrajectory


class ExperimentType(str, Enum):
    """Methodology for validating an unproven assumption pre-launch."""

    PILOT_PROTOTYPE = "PILOT_PROTOTYPE"
    WIZARD_OF_OZ = "WIZARD_OF_OZ"
    SHADOW_RUN = "SHADOW_RUN"
    INTERVIEW_OR_SURVEY = "INTERVIEW_OR_SURVEY"
    SMOKE_TEST = "SMOKE_TEST"


class ValidationExperiment(BaseModel):
    """A targeted low-cost test designed to stress-test a critical assumption before release."""

    id: str = Field(description="Unique experiment ID")
    target_assumption_id: str = Field(description="Assumption being tested")
    title: str = Field(description="Short title of the proposed test")
    experiment_type: ExperimentType = Field(description="Method of validation")
    setup_description: str = Field(
        description="Concrete instructions on how to run this experiment"
    )
    duration_days: int = Field(ge=1, description="Estimated duration in days")
    cost_estimate: str = Field(description="Estimated cost/effort (e.g. 'Low (< $100)', 'Zero')")
    success_threshold: str = Field(
        description="Threshold needed to proceed (e.g. '>90% status accuracy over 7 days')"
    )


class RiskToValidate(BaseModel):
    """A quantified, stress-tested risk question derived from failure trajectories."""

    id: str = Field(description="Unique risk ID")
    title: str = Field(description="Core risk name")
    question_to_validate: str = Field(
        description="Pivotal inquiry (e.g. 'How accurate must machine availability be for students to keep trusting the app?')"
    )
    associated_trajectory_id: str = Field(description="The underlying failure trajectory")
    critical_metric: str = Field(
        description="Key metric to monitor (e.g. 'Availability accuracy delta')"
    )
    recommended_experiment: ValidationExperiment | None = Field(
        default=None,
        description="Suggested experiment to validate before launch",
    )


class StressTestReport(BaseModel):
    """The complete executive output artifact of the PRISM system."""

    product_id: str = Field(description="ID of the analyzed product")
    product_name: str = Field(description="Name of the analyzed product")
    generated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp of report generation",
    )
    executive_summary: str = Field(description="High-level overview of vulnerabilities discovered")
    assumptions_evaluated: list[Assumption] = Field(
        default_factory=list,
        description="Assumptions extracted and stress-tested",
    )
    evidence_gathered: list[EvidenceItem] = Field(
        default_factory=list,
        description="Curated evidence supporting or refuting claims",
    )
    failure_trajectories: list[FailureTrajectory] = Field(
        default_factory=list,
        description="Discovered multi-step failure scenarios",
    )
    risks_to_validate: list[RiskToValidate] = Field(
        default_factory=list,
        description="Actionable questions and boundaries to validate",
    )
    grounding_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Proportion of claims substantiated by empirical evidence",
    )
