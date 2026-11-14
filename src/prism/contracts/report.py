"""Synthesis and Stress-Test Report contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Self

from pydantic import AwareDatetime, Field, model_validator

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


class CitationAuditResult(PrismContract):
    """Persist the citation decision used to calculate a report's grounding rate."""

    trajectory_id: str = Field(min_length=1)
    citation_supported: bool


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
    citation_audits: tuple[CitationAuditResult, ...] = Field(
        default_factory=tuple,
        description="One citation decision for each failure trajectory",
    )
    grounding_rate: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Fraction of unique supplied trajectories passing citation audits; not a failure probability or semantic verification score",
    )

    @model_validator(mode="after")
    def _validate_cross_field_integrity(self) -> Self:
        """Validate cross-field relational consistency, unique IDs, and grounding-rate honesty."""
        # 1. Unique IDs per collection
        assumption_ids: set[str] = set()
        for assumption in self.assumptions_evaluated:
            if assumption.id in assumption_ids:
                raise ValueError(f"Duplicate assumption ID: {assumption.id}")
            assumption_ids.add(assumption.id)

        evidence_ids: set[str] = set()
        for evidence in self.evidence_gathered:
            if evidence.id in evidence_ids:
                raise ValueError(f"Duplicate evidence ID: {evidence.id}")
            evidence_ids.add(evidence.id)

        trajectories_by_id: dict[str, FailureTrajectory] = {}
        for trajectory in self.failure_trajectories:
            if trajectory.id in trajectories_by_id:
                raise ValueError(f"Duplicate trajectory ID: {trajectory.id}")
            trajectories_by_id[trajectory.id] = trajectory
            if trajectory.trigger_assumption_id not in assumption_ids:
                raise ValueError(
                    f"Trajectory '{trajectory.id}' trigger assumption '{trajectory.trigger_assumption_id}' "
                    "not found in evaluated assumptions"
                )

        risk_ids: set[str] = set()
        risk_trajectory_ids: set[str] = set()
        experiment_ids: set[str] = set()
        for risk in self.risks_to_validate:
            if risk.id in risk_ids:
                raise ValueError(f"Duplicate risk ID: {risk.id}")
            risk_ids.add(risk.id)

            # 2. Every risk must reference an existing trajectory
            if risk.associated_trajectory_id not in trajectories_by_id:
                raise ValueError(
                    f"Risk '{risk.id}' references nonexistent trajectory '{risk.associated_trajectory_id}'"
                )
            traj = trajectories_by_id[risk.associated_trajectory_id]
            if risk.associated_trajectory_id in risk_trajectory_ids:
                raise ValueError(f"Multiple risks reference trajectory '{traj.id}'")
            risk_trajectory_ids.add(traj.id)

            # 3. Every experiment must reference the correct existing assumption
            exp = risk.recommended_experiment
            if exp is None:
                raise ValueError(f"Risk '{risk.id}' has no recommended experiment")
            if exp.id in experiment_ids:
                raise ValueError(f"Duplicate experiment ID: {exp.id}")
            experiment_ids.add(exp.id)

            if exp.target_assumption_id not in assumption_ids:
                raise ValueError(
                    f"Experiment '{exp.id}' in risk '{risk.id}' references nonexistent assumption "
                    f"'{exp.target_assumption_id}'"
                )
            if exp.target_assumption_id != traj.trigger_assumption_id:
                raise ValueError(
                    f"Experiment '{exp.id}' target assumption '{exp.target_assumption_id}' does not "
                    f"match associated trajectory '{traj.id}' trigger assumption '{traj.trigger_assumption_id}'"
                )

        if risk_trajectory_ids != set(trajectories_by_id):
            raise ValueError("Every failure trajectory requires exactly one risk")

        # 4. All assumptions must belong to the report product
        for assumption in self.assumptions_evaluated:
            if assumption.product_id != self.product_id:
                raise ValueError(
                    f"Assumption '{assumption.id}' product '{assumption.product_id}' does not match "
                    f"report product '{self.product_id}'"
                )

        # 5. Every trajectory has one persisted citation decision; the rate must match it.
        audit_by_id: dict[str, CitationAuditResult] = {}
        for audit in self.citation_audits:
            if audit.trajectory_id in audit_by_id:
                raise ValueError(f"Duplicate citation audit for trajectory '{audit.trajectory_id}'")
            audit_by_id[audit.trajectory_id] = audit
        if set(audit_by_id) != set(trajectories_by_id):
            raise ValueError("Citation audits must cover exactly the failure trajectories")

        total = len(self.failure_trajectories)
        expected_rate = (
            sum(audit.citation_supported for audit in audit_by_id.values()) / total
            if total
            else 0.0
        )
        if abs(self.grounding_rate - expected_rate) > 1e-12:
            raise ValueError(
                f"Grounding rate {self.grounding_rate} does not match citation audits ({expected_rate})"
            )

        return self
