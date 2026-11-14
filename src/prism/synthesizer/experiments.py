"""Deterministic, low-cost test proposals; thresholds are not empirical findings."""

from __future__ import annotations

import hashlib

from prism.contracts.assumption import Assumption, AssumptionCategory
from prism.contracts.report import ExperimentType, ValidationExperiment
from prism.contracts.scenario import FailureTrajectory, TerminalOutcome


def _stable_id(prefix: str, trajectory_id: str) -> str:
    return f"{prefix}-{hashlib.sha256(trajectory_id.encode('utf-8')).hexdigest()[:20]}"


def critical_metric(trajectory: FailureTrajectory) -> str:
    """Use the supplied observable consequence without inferring domain facts."""
    if not trajectory.steps:
        raise ValueError("A validation experiment requires at least one failure step")
    return f'Trials exhibiting "{trajectory.steps[-1].direct_consequence}" / completed trials'


def generate_experiment(
    assumption: Assumption, trajectory: FailureTrajectory
) -> ValidationExperiment:
    """Propose a bounded screening test tied to the original assumption and scenario.

    Sample size, budget, duration, and decision rule are planning defaults, never
    estimates of market outcomes. Passing only motivates a larger validation study.
    """
    if trajectory.trigger_assumption_id != assumption.id:
        raise ValueError("Trajectory must target the supplied assumption")
    metric = critical_metric(trajectory)
    if trajectory.terminal_outcome == TerminalOutcome.SAFETY_OR_COMPLIANCE_INCIDENT:
        method, days = ExperimentType.SHADOW_RUN, 1
        procedure = (
            "Run a tabletop replay with synthetic inputs and a domain reviewer; "
            "do not expose participants to the hypothesized hazard."
        )
    elif assumption.category == AssumptionCategory.OPERATIONS_AND_SCALABILITY:
        method, days = ExperimentType.SHADOW_RUN, 7
        procedure = (
            "Replay 10 representative workflow cases in an isolated spreadsheet or staging copy; "
            "compare the proposed workflow with a manual reference log."
        )
    elif assumption.category == AssumptionCategory.FUNCTIONALITY_EDGE_CASES:
        method, days = ExperimentType.PILOT_PROTOTYPE, 3
        procedure = (
            "Build a paper or local mock prototype and replay 10 boundary cases; "
            "record expected and observed results side by side."
        )
    elif assumption.category == AssumptionCategory.PRICING_AND_COMPETITION:
        method, days = ExperimentType.SMOKE_TEST, 2
        procedure = (
            "Show a clearly labeled concept page to 5 target participants in 2 simulated "
            "choice rounds each; use hypothetical choices without collecting payments."
        )
    else:
        method, days = ExperimentType.WIZARD_OF_OZ, 2
        procedure = (
            "Recruit 5 consenting target participants for 2 mock task rounds each; "
            "manually deliver the proposed interaction using paper screens or a clickable mock."
        )
    steps = " ".join(
        f"{step.step_number}. Actor: {step.actor}; event: {step.event_description}; "
        f"observe: {step.direct_consequence}."
        for step in trajectory.steps
    )
    return ValidationExperiment(
        id=_stable_id("experiment", trajectory.id),
        target_assumption_id=assumption.id,
        title=f"Proposed screening test: {trajectory.title}",
        experiment_type=method,
        setup_description=(
            f'Assumption under test: "{assumption.statement}". {procedure} '
            f"Use this supplied scenario as a hypothesis, not an observed outcome: {steps} "
            f"Log each completed trial, whether the final consequence occurs, which earlier "
            f"steps occurred, and participant feedback or reviewer notes. Measure: {metric}. "
            "Complete 10 trials; fewer are "
            "inconclusive. Agree on the decision rule before testing."
        ),
        duration_days=days,
        cost_estimate="Proposed budget: <= $100 and <= 1 staff-day, excluding recruitment costs",
        success_threshold=(
            f"Proposed screening criterion (not evidence-derived): 0 of 10 completed trials "
            f"exhibit the final consequence. Metric: {metric}. Any recurrence triggers revision "
            "and retesting; zero recurrences permits only a larger validation study, not launch "
            "or a claim of safety, compliance, or market success."
        ),
    )
