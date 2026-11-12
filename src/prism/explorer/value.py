"""Deterministic, explainable trajectory evaluator and value function (TASK-3.3).

Scores cascading failure trajectories across four local dimensions—likelihood
(plausibility), severity, persona behavioral risk, and empirical evidence
grounding—plus peer-level branch diversity at collection/tree aggregation
boundaries. Reuses TASK-3.2's PersonaSimulator and Sprint-2 grounding logic
without duplicating behavioral transition equations or adding brittle keyword
heuristics.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from typing import Annotated, Protocol, Self

from pydantic import BeforeValidator, Field, model_validator
from pydantic_core import PydanticCustomError

from prism.contracts.assumption import AssumptionPriority, ValidationStatus
from prism.contracts.base import PrismContract
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    GroundingAssessment,
    GroundingLevel,
    calculate_source_fingerprint,
)
from prism.contracts.product import Persona
from prism.contracts.scenario import (
    FailureStep,
    FailureTrajectory,
    ScenarioTree,
    TerminalOutcome,
)
from prism.explorer.tree import LATSSearch, ScenarioState, SearchNode
from prism.investigator.grounding import evaluate_grounding
from prism.simulator.user import (
    BehavioralAction,
    PersonaSimulator,
    TrajectorySimulationResult,
    create_trajectory_evaluator,
)

DEFAULT_POLICY_VERSION = "prism.trajectory_value.v1"

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class _EvidenceStoreLike(Protocol):
    def get_item(self, item_id: str) -> EvidenceItem | None: ...


def _reject_bool_and_nonfinite(value: object) -> float:
    """Validate that a numeric input is a finite int/float and never a bool."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PydanticCustomError(
            "finite_real_number",
            "must be a finite real number (bool and non-numeric types are rejected)",
        )
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError("numeric value exceeds finite floating-point range") from exc
    if not math.isfinite(numeric):
        raise ValueError("numeric value must be finite (NaN and Infinity are rejected)")
    return numeric


def _validate_strict_nonnegative_int(value: object) -> int:
    """Validate that an integer field is an int >= 0 and not a bool or float."""
    if isinstance(value, bool) or type(value) is not int:
        raise ValueError("must be a non-negative integer (bool and float are rejected)")
    if value < 0:
        raise ValueError("must be >= 0")
    return value


def _validate_unit_float_arg(value: object, *, name: str) -> float:
    """Validate a runtime numeric score in [0.0, 1.0], rejecting bool/NaN/Inf."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a finite number in [0.0, 1.0]")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number in [0.0, 1.0]") from exc
    if not math.isfinite(numeric) or not 0.0 <= numeric <= 1.0:
        raise ValueError(f"{name} must be a finite number in [0.0, 1.0]")
    return numeric


def _clamp01(value: float) -> float:
    """Clamp a finite numeric value strictly into [0.0, 1.0]."""
    if not math.isfinite(value):
        raise ValueError("intermediate score became non-finite")
    return max(0.0, min(1.0, float(value)))


def _normalize_weights(*weights: float, label: str) -> tuple[float, ...]:
    """Validate non-negative finite weights with positive finite sum and normalize."""
    validated = [_reject_bool_and_nonfinite(w) for w in weights]
    if any(w < 0.0 for w in validated):
        raise ValueError(f"{label} must be non-negative")
    total = sum(validated)
    if not math.isfinite(total) or total <= 0.0:
        raise ValueError(f"sum of {label} must be finite and strictly positive")
    return tuple(w / total for w in validated)


UnitFloat = Annotated[
    float,
    BeforeValidator(_reject_bool_and_nonfinite),
    Field(ge=0.0, le=1.0, allow_inf_nan=False),
]
PositiveFractionFloat = Annotated[
    float,
    BeforeValidator(_reject_bool_and_nonfinite),
    Field(gt=0.0, le=1.0, allow_inf_nan=False),
]
OpenUnitFloat = Annotated[
    float,
    BeforeValidator(_reject_bool_and_nonfinite),
    Field(gt=0.0, lt=1.0, allow_inf_nan=False),
]
DiversityWeightFloat = Annotated[
    float,
    BeforeValidator(_reject_bool_and_nonfinite),
    Field(ge=0.0, lt=1.0, allow_inf_nan=False),
]
NonNegativeFloat = Annotated[
    float,
    BeforeValidator(_reject_bool_and_nonfinite),
    Field(ge=0.0, allow_inf_nan=False),
]
StrictNonNegativeInt = Annotated[
    int,
    BeforeValidator(_validate_strict_nonnegative_int),
    Field(ge=0),
]


class EvidenceSupportStatus(str, Enum):
    """Empirical verification status of evidence references attached to a state."""

    VERIFIED = "VERIFIED"
    PARTIAL = "PARTIAL"
    UNVERIFIED = "UNVERIFIED"
    MISSING = "MISSING"


class TerminalOutcomeSeverityConfig(PrismContract):
    """Domain severity weights per TerminalOutcome taxonomy (non-keyword)."""

    safety_or_compliance_incident: UnitFloat = Field(
        default=1.00,
        description="Highest severity: safety, regulatory, or compliance incidents.",
    )
    financial_loss: UnitFloat = Field(
        default=0.88,
        description="Severe direct monetary harm to users or operator.",
    )
    trust_erosion: UnitFloat = Field(
        default=0.82,
        description="Systemic product/brand trust collapse causing lasting disuse.",
    )
    product_backfire: UnitFloat = Field(
        default=0.78,
        description="Product actively produces the opposite of its intended outcome.",
    )
    operational_bottleneck: UnitFloat = Field(
        default=0.68,
        description="Workflow or throughput blockage impairing normal usage.",
    )
    user_churn_or_disuse: UnitFloat = Field(
        default=0.62,
        description="Individual user abandonment without systemic safety or financial harm.",
    )

    def for_outcome(self, outcome: TerminalOutcome | None) -> float:
        """Return configured severity tier for a TerminalOutcome (0.0 if incomplete)."""
        if outcome is None:
            return 0.0
        mapping = {
            TerminalOutcome.SAFETY_OR_COMPLIANCE_INCIDENT: self.safety_or_compliance_incident,
            TerminalOutcome.FINANCIAL_LOSS: self.financial_loss,
            TerminalOutcome.TRUST_EROSION: self.trust_erosion,
            TerminalOutcome.PRODUCT_BACKFIRE: self.product_backfire,
            TerminalOutcome.OPERATIONAL_BOTTLENECK: self.operational_bottleneck,
            TerminalOutcome.USER_CHURN_OR_DISUSE: self.user_churn_or_disuse,
        }
        return float(mapping[outcome])


class CriticalityWeightConfig(PrismContract):
    """Structured severity weights mapped from AssumptionPriority."""

    critical: UnitFloat = Field(default=1.00, description="Critical survival assumption.")
    high: UnitFloat = Field(default=0.75, description="High-priority assumption.")
    medium: UnitFloat = Field(default=0.50, description="Moderate-priority assumption.")
    low: UnitFloat = Field(default=0.25, description="Low-priority assumption.")

    def for_priority(self, priority: AssumptionPriority) -> float:
        """Return configured criticality score for an AssumptionPriority."""
        mapping = {
            AssumptionPriority.CRITICAL: self.critical,
            AssumptionPriority.HIGH: self.high,
            AssumptionPriority.MEDIUM: self.medium,
            AssumptionPriority.LOW: self.low,
        }
        return float(mapping[priority])


class ValidationStatusPriorConfig(PrismContract):
    """Prior failure plausibility per Assumption ValidationStatus.

    Reflects PRISM's Grounding semantics: VULNERABLE/REFUTED indicate empirical
    evidence of failure; GROUNDED indicates the assumption holds under tested
    conditions (so a failure cascade assuming its collapse receives a low prior);
    UNINVESTIGATED stays conservatively low rather than imputed as 0.50.
    """

    vulnerable: UnitFloat = Field(default=0.85, description="Empirically confirmed vulnerable.")
    refuted: UnitFloat = Field(default=0.80, description="Assumption empirically refuted.")
    contradictory: UnitFloat = Field(default=0.50, description="Mixed/contradictory evidence.")
    uninvestigated: UnitFloat = Field(
        default=0.25,
        description="Conservative low prior when empirical investigation has not occurred.",
    )
    grounded: UnitFloat = Field(
        default=0.10,
        description="Assumption is empirically supported as viable, lowering failure prior.",
    )
    confidence_blend_weight: UnitFloat = Field(
        default=0.50,
        description="Blend factor incorporating assumption.confidence_score when present.",
    )

    def for_assumption(self, status: ValidationStatus, confidence: float | None) -> float:
        """Compute assumption failure prior combining ValidationStatus and confidence."""
        base_map = {
            ValidationStatus.VULNERABLE: self.vulnerable,
            ValidationStatus.REFUTED: self.refuted,
            ValidationStatus.CONTRADICTORY: self.contradictory,
            ValidationStatus.UNINVESTIGATED: self.uninvestigated,
            ValidationStatus.GROUNDED: self.grounded,
        }
        base = float(base_map[status])
        if confidence is None:
            return base

        w = float(self.confidence_blend_weight)
        if status in (ValidationStatus.VULNERABLE, ValidationStatus.REFUTED):
            return _clamp01((1.0 - w) * base + w * confidence)
        if status == ValidationStatus.GROUNDED:
            # Higher confidence in a GROUNDED (viable) assumption reduces failure prior.
            return _clamp01(base * (1.0 - w * confidence))
        if status == ValidationStatus.CONTRADICTORY:
            return _clamp01((1.0 - 0.5 * w) * base + 0.5 * w * confidence)
        # UNINVESTIGATED remains capped near its conservative base.
        return _clamp01((1.0 - 0.5 * w) * base + 0.5 * w * min(base, confidence))


class BehavioralActionRiskConfig(PrismContract):
    """Ordinal behavioral disposition risk levels aligned with BehavioralAction."""

    continue_risk: UnitFloat = Field(default=0.10, description="User continues normal usage.")
    retry_risk: UnitFloat = Field(default=0.30, description="User retries after minor friction.")
    seek_help_risk: UnitFloat = Field(default=0.50, description="High confusion requires help.")
    switch_channel_risk: UnitFloat = Field(
        default=0.70, description="User falls back to analog/alternative workarounds."
    )
    abandon_risk: UnitFloat = Field(default=0.85, description="User abandons product workflow.")
    escalate_risk: UnitFloat = Field(
        default=1.00, description="Severe trust collapse or escalation."
    )

    def for_action(self, action: BehavioralAction) -> float:
        """Return ordinal behavioral risk level for a simulated BehavioralAction."""
        mapping = {
            BehavioralAction.CONTINUE: self.continue_risk,
            BehavioralAction.RETRY: self.retry_risk,
            BehavioralAction.SEEK_HELP: self.seek_help_risk,
            BehavioralAction.SWITCH_CHANNEL: self.switch_channel_risk,
            BehavioralAction.ABANDON: self.abandon_risk,
            BehavioralAction.ESCALATE: self.escalate_risk,
        }
        return float(mapping[action])


class TrajectoryEvaluatorConfig(PrismContract):
    """Single validated configuration object for trajectory scoring and diversity.

    All top-level component weights and internal sub-weight groups are validated
    as finite non-negative numbers with positive sums and automatically
    normalized upon construction.
    """

    policy_version: str = Field(
        default=DEFAULT_POLICY_VERSION,
        min_length=1,
        description="Explicit version identifier for scoring reproducibility.",
    )

    # Top-level local risk weights (normalized to sum to 1.0)
    likelihood_weight: NonNegativeFloat = Field(
        default=0.30,
        description="Weight on failure plausibility/likelihood (highest single driver).",
    )
    severity_weight: NonNegativeFloat = Field(
        default=0.25,
        description="Weight on domain outcome severity and assumption criticality.",
    )
    behavioral_risk_weight: NonNegativeFloat = Field(
        default=0.25,
        description="Weight on persona-calibrated TASK-3.2 behavioral degradation.",
    )
    evidence_weight: NonNegativeFloat = Field(
        default=0.20,
        description="Weight on independent empirical grounding quality.",
    )

    # Tree-level diversity blending weight (only applied when peer trajectories exist)
    branch_diversity_weight: DiversityWeightFloat = Field(
        default=0.10,
        description="Blend weight for peer branch diversity at collection/tree boundary.",
    )

    # TASK-3.2 simulator state weights (trust decay, physical friction, cognitive load)
    simulator_weights: tuple[NonNegativeFloat, NonNegativeFloat, NonNegativeFloat] = Field(
        default=(0.5, 0.3, 0.2),
        description="Normalized (trust, friction, load) weights forwarded to PersonaSimulator.",
    )

    # Behavioral risk sub-weights
    simulator_risk_subweight: NonNegativeFloat = Field(
        default=0.75,
        description="Weight on continuous TASK-3.2 trajectory risk_score.",
    )
    behavioral_action_subweight: NonNegativeFloat = Field(
        default=0.25,
        description="Weight on discrete terminal BehavioralAction disposition level.",
    )

    # Severity sub-weights
    outcome_severity_subweight: NonNegativeFloat = Field(
        default=0.50,
        description="Weight on TerminalOutcome domain severity tier.",
    )
    behavioral_severity_subweight: NonNegativeFloat = Field(
        default=0.30,
        description="Weight on simulated persona degradation impact.",
    )
    criticality_severity_subweight: NonNegativeFloat = Field(
        default=0.20,
        description="Weight on AssumptionPriority criticality.",
    )

    # Likelihood / plausibility sub-weights
    evidence_plausibility_subweight: NonNegativeFloat = Field(
        default=0.45,
        description="Weight on verified independent vulnerability evidence.",
    )
    assumption_prior_subweight: NonNegativeFloat = Field(
        default=0.25,
        description="Weight on assumption ValidationStatus + confidence prior.",
    )
    coherence_plausibility_subweight: NonNegativeFloat = Field(
        default=0.30,
        description="Weight on causal step uniqueness and simulator outcome coherence.",
    )

    # Evidence scoring curve & directional penalties
    single_source_evidence_factor: OpenUnitFloat = Field(
        default=0.55,
        description="Single independent source factor in 1 - (1 - f)^n saturation curve.",
    )
    neutral_evidence_factor: UnitFloat = Field(
        default=0.25,
        description="Modest contextual weight when only NEUTRAL independent items exist.",
    )
    contradiction_penalty_weight: NonNegativeFloat = Field(
        default=1.0,
        description="Penalty denominator weight per independent CONTRADICTORY source.",
    )
    feasibility_penalty_weight: NonNegativeFloat = Field(
        default=1.5,
        description="Penalty denominator weight per independent SUPPORTS_FEASIBILITY source.",
    )

    # Causal coherence floors
    behavioral_outcome_alignment_floor: UnitFloat = Field(
        default=0.85,
        description="Alignment when simulator reaches any terminal breach vs claimed outcome.",
    )
    nonbehavioral_outcome_alignment_floor: UnitFloat = Field(
        default=0.35,
        description="Base causal alignment floor for non-behavioral terminal outcomes.",
    )
    incomplete_coherence_risk_weight: UnitFloat = Field(
        default=0.50,
        description="Share of simulator risk vs step uniqueness for incomplete path coherence.",
    )

    # Incomplete-path separation ceiling (aligned with TASK-3.2 incomplete band)
    incomplete_score_cap: PositiveFractionFloat = Field(
        default=0.55,
        description="Maximum composite score achievable by incomplete non-terminal paths.",
    )

    # Pairwise diversity metric sub-weights
    diversity_outcome_weight: NonNegativeFloat = Field(
        default=0.25, description="Weight on TerminalOutcome difference."
    )
    diversity_assumption_weight: NonNegativeFloat = Field(
        default=0.15, description="Weight on trigger assumption ID difference."
    )
    diversity_step_jaccard_weight: NonNegativeFloat = Field(
        default=0.25, description="Weight on normalized step-set Jaccard distance."
    )
    diversity_sequence_weight: NonNegativeFloat = Field(
        default=0.15, description="Weight on positional step-sequence difference."
    )
    diversity_token_weight: NonNegativeFloat = Field(
        default=0.20, description="Weight on normalized step-content token Jaccard distance."
    )

    # Structured domain lookup tables
    terminal_outcome_severity: TerminalOutcomeSeverityConfig = Field(
        default_factory=TerminalOutcomeSeverityConfig
    )
    criticality_weights: CriticalityWeightConfig = Field(default_factory=CriticalityWeightConfig)
    status_priors: ValidationStatusPriorConfig = Field(default_factory=ValidationStatusPriorConfig)
    behavioral_action_risks: BehavioralActionRiskConfig = Field(
        default_factory=BehavioralActionRiskConfig
    )

    @model_validator(mode="after")
    def _normalize_all_weight_groups(self) -> Self:
        nl, ns, nb, ne = _normalize_weights(
            self.likelihood_weight,
            self.severity_weight,
            self.behavioral_risk_weight,
            self.evidence_weight,
            label="component weights",
        )
        object.__setattr__(self, "likelihood_weight", nl)
        object.__setattr__(self, "severity_weight", ns)
        object.__setattr__(self, "behavioral_risk_weight", nb)
        object.__setattr__(self, "evidence_weight", ne)

        sim_w = _normalize_weights(*self.simulator_weights, label="simulator_weights")
        object.__setattr__(self, "simulator_weights", sim_w)

        sr, sa = _normalize_weights(
            self.simulator_risk_subweight,
            self.behavioral_action_subweight,
            label="behavioral sub-weights",
        )
        object.__setattr__(self, "simulator_risk_subweight", sr)
        object.__setattr__(self, "behavioral_action_subweight", sa)

        so, sb, sc = _normalize_weights(
            self.outcome_severity_subweight,
            self.behavioral_severity_subweight,
            self.criticality_severity_subweight,
            label="severity sub-weights",
        )
        object.__setattr__(self, "outcome_severity_subweight", so)
        object.__setattr__(self, "behavioral_severity_subweight", sb)
        object.__setattr__(self, "criticality_severity_subweight", sc)

        pe, pa, pc = _normalize_weights(
            self.evidence_plausibility_subweight,
            self.assumption_prior_subweight,
            self.coherence_plausibility_subweight,
            label="plausibility sub-weights",
        )
        object.__setattr__(self, "evidence_plausibility_subweight", pe)
        object.__setattr__(self, "assumption_prior_subweight", pa)
        object.__setattr__(self, "coherence_plausibility_subweight", pc)

        do, da, dj, ds, dt = _normalize_weights(
            self.diversity_outcome_weight,
            self.diversity_assumption_weight,
            self.diversity_step_jaccard_weight,
            self.diversity_sequence_weight,
            self.diversity_token_weight,
            label="diversity weights",
        )
        object.__setattr__(self, "diversity_outcome_weight", do)
        object.__setattr__(self, "diversity_assumption_weight", da)
        object.__setattr__(self, "diversity_step_jaccard_weight", dj)
        object.__setattr__(self, "diversity_sequence_weight", ds)
        object.__setattr__(self, "diversity_token_weight", dt)
        return self


class EvidenceEvaluation(PrismContract):
    """Structured empirical evidence audit for a ScenarioState."""

    cited_evidence_ids: tuple[str, ...] = Field(default_factory=tuple)
    raw_cited_count: StrictNonNegativeInt = 0
    resolved_evidence_ids: tuple[str, ...] = Field(default_factory=tuple)
    unresolved_evidence_ids: tuple[str, ...] = Field(default_factory=tuple)
    independent_source_count: StrictNonNegativeInt = 0
    vulnerability_source_count: StrictNonNegativeInt = 0
    feasibility_source_count: StrictNonNegativeInt = 0
    contradictory_source_count: StrictNonNegativeInt = 0
    neutral_source_count: StrictNonNegativeInt = 0
    grounding_level: GroundingLevel = GroundingLevel.NO_EVIDENCE_FOUND
    status: EvidenceSupportStatus = EvidenceSupportStatus.MISSING
    has_missing_evidence: bool = True
    score: UnitFloat = 0.0
    notes: str = Field(min_length=1)


class TrajectoryScoreBreakdown(PrismContract):
    """Transparent multi-dimensional component breakdown for a trajectory evaluation."""

    likelihood_score: UnitFloat
    severity_score: UnitFloat
    behavioral_risk_score: UnitFloat
    evidence_score: UnitFloat
    branch_diversity_score: UnitFloat | None = None
    local_score: UnitFloat
    final_score: UnitFloat
    simulator_risk_score: UnitFloat
    simulator_lats_score: UnitFloat
    policy_version: str = Field(min_length=1)


class TrajectoryEvaluation(PrismContract):
    """Complete immutable evaluation result for a ScenarioState."""

    state: ScenarioState
    is_terminal: bool
    has_steps: bool
    breakdown: TrajectoryScoreBreakdown
    evidence: EvidenceEvaluation
    simulation: TrajectorySimulationResult
    explanation: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)

    @property
    def score(self) -> float:
        return self.breakdown.final_score

    @property
    def likelihood_score(self) -> float:
        return self.breakdown.likelihood_score

    @property
    def severity_score(self) -> float:
        return self.breakdown.severity_score

    @property
    def behavioral_risk_score(self) -> float:
        return self.breakdown.behavioral_risk_score

    @property
    def evidence_score(self) -> float:
        return self.breakdown.evidence_score

    @property
    def branch_diversity_score(self) -> float | None:
        return self.breakdown.branch_diversity_score


class ScenarioTreeEvaluation(PrismContract):
    """Tree-level aggregation deliverable combining ScenarioTree and diagnostics."""

    tree: ScenarioTree
    evaluations: tuple[TrajectoryEvaluation, ...] = Field(default_factory=tuple)
    overall_diversity_score: UnitFloat = 0.0
    mean_trajectory_score: UnitFloat = 0.0
    excluded_incomplete_count: StrictNonNegativeInt = 0
    deduplicated_count: StrictNonNegativeInt = 0
    policy_version: str = Field(min_length=1)
    explanation: str = Field(min_length=1)


def _normalize_text(text: str) -> str:
    return " ".join(text.casefold().split())


def _step_signature(step: FailureStep) -> tuple[str, str, str, str]:
    return (
        _normalize_text(step.actor),
        _normalize_text(step.event_description),
        _normalize_text(step.direct_consequence),
        _normalize_text(step.emotional_or_friction_impact),
    )


def _validate_state_steps(state: ScenarioState) -> None:
    if any(step.step_number != i for i, step in enumerate(state.steps, start=1)):
        raise ValueError("state steps must be consecutively numbered starting at 1")


def _extract_trajectory_view(
    item: ScenarioState | FailureTrajectory | TrajectoryEvaluation,
) -> tuple[str, TerminalOutcome | None, tuple[FailureStep, ...]]:
    if isinstance(item, TrajectoryEvaluation):
        state = item.state
        return state.assumption.id, state.terminal_outcome, state.steps
    if isinstance(item, ScenarioState):
        return item.assumption.id, item.terminal_outcome, item.steps
    if isinstance(item, FailureTrajectory):
        return item.trigger_assumption_id, item.terminal_outcome, item.steps
    raise TypeError(
        "expected ScenarioState, FailureTrajectory, or TrajectoryEvaluation; "
        f"got {type(item).__name__}"
    )


def _canonical_equivalence_key(
    item: ScenarioState | FailureTrajectory | TrajectoryEvaluation,
) -> tuple[str, TerminalOutcome | None, tuple[tuple[str, str, str, str], ...]]:
    assumption_id, outcome, steps = _extract_trajectory_view(item)
    return (
        _normalize_text(assumption_id),
        outcome,
        tuple(_step_signature(step) for step in steps),
    )


def build_trajectory_id(state: ScenarioState) -> str:
    """Create a deterministic, collision-resistant SHA-256 trajectory ID."""
    if not isinstance(state, ScenarioState):
        raise TypeError("state must be a ScenarioState")
    _validate_state_steps(state)
    payload = {
        "assumption_id": state.assumption.id,
        "persona_id": state.persona.id,
        "terminal_outcome": state.terminal_outcome.value if state.terminal_outcome else None,
        "steps": [
            {
                "step_number": step.step_number,
                "actor": step.actor,
                "event_description": step.event_description,
                "direct_consequence": step.direct_consequence,
                "emotional_or_friction_impact": step.emotional_or_friction_impact,
            }
            for step in state.steps
        ],
        "supporting_evidence_ids": list(state.supporting_evidence_ids),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )
    digest = hashlib.sha256(encoded).hexdigest()[:16]
    return f"traj_{digest}"


def build_trajectory_title(state: ScenarioState) -> str:
    """Create a deterministic human-readable scenario title without randomized hash()."""
    if not isinstance(state, ScenarioState):
        raise TypeError("state must be a ScenarioState")
    outcome_label = (
        state.terminal_outcome.value.replace("_", " ").title()
        if state.terminal_outcome is not None
        else "Incomplete Path"
    )
    source_text = state.steps[-1].event_description if state.steps else state.assumption.statement
    cleaned = " ".join(source_text.split())
    max_len = 64
    if len(cleaned) > max_len:
        truncated = cleaned[:max_len].rsplit(" ", 1)[0].rstrip(".,;:")
        focus = f"{truncated or cleaned[:max_len]}..."
    else:
        focus = cleaned.rstrip(".,;:")
    return f"{outcome_label}: {focus or state.assumption.id}"


def _step_tokens(steps: Sequence[FailureStep]) -> set[str]:
    tokens: set[str] = set()
    for step in steps:
        combined = (
            f"{step.actor} {step.event_description} "
            f"{step.direct_consequence} {step.emotional_or_friction_impact}"
        ).casefold()
        tokens.update(_TOKEN_RE.findall(combined))
    return tokens


def compute_pairwise_diversity(
    first: ScenarioState | FailureTrajectory | TrajectoryEvaluation,
    second: ScenarioState | FailureTrajectory | TrajectoryEvaluation,
    *,
    config: TrajectoryEvaluatorConfig | None = None,
) -> float:
    """Compute normalized pairwise dissimilarity in [0.0, 1.0] between two trajectories."""
    cfg = config if config is not None else TrajectoryEvaluatorConfig()
    if not isinstance(cfg, TrajectoryEvaluatorConfig):
        raise TypeError("config must be a TrajectoryEvaluatorConfig or None")

    asm_a, out_a, steps_a = _extract_trajectory_view(first)
    asm_b, out_b, steps_b = _extract_trajectory_view(second)

    outcome_dist = 0.0 if out_a == out_b else 1.0
    assumption_dist = 0.0 if _normalize_text(asm_a) == _normalize_text(asm_b) else 1.0

    sigs_a = [_step_signature(step) for step in steps_a]
    sigs_b = [_step_signature(step) for step in steps_b]
    set_a, set_b = set(sigs_a), set(sigs_b)
    if not set_a and not set_b:
        step_jaccard_dist = 0.0
    else:
        step_jaccard_dist = 1.0 - (len(set_a & set_b) / len(set_a | set_b))

    max_len = max(len(sigs_a), len(sigs_b))
    if max_len == 0:
        sequence_dist = 0.0
    else:
        mismatches = sum(
            1
            for idx in range(max_len)
            if idx >= len(sigs_a) or idx >= len(sigs_b) or sigs_a[idx] != sigs_b[idx]
        )
        sequence_dist = mismatches / max_len

    tokens_a = _step_tokens(steps_a)
    tokens_b = _step_tokens(steps_b)
    if not tokens_a and not tokens_b:
        token_dist = 0.0
    else:
        token_dist = 1.0 - (len(tokens_a & tokens_b) / len(tokens_a | tokens_b))

    distance = (
        cfg.diversity_outcome_weight * outcome_dist
        + cfg.diversity_assumption_weight * assumption_dist
        + cfg.diversity_step_jaccard_weight * step_jaccard_dist
        + cfg.diversity_sequence_weight * sequence_dist
        + cfg.diversity_token_weight * token_dist
    )
    return _clamp01(distance)


def compute_branch_diversity(
    target: ScenarioState | FailureTrajectory | TrajectoryEvaluation,
    peers: Sequence[ScenarioState | FailureTrajectory | TrajectoryEvaluation],
    *,
    config: TrajectoryEvaluatorConfig | None = None,
) -> float:
    """Compute peer-relative diversity for a trajectory in [0.0, 1.0].

    Returns 0.0 if peers is empty or if any peer is canonically equivalent to
    target (duplicate branches receive no diversity reward). Repeated identical
    peers are deduplicated before averaging so duplicate siblings cannot skew
    the diversity score of distinct branches.
    """
    cfg = config if config is not None else TrajectoryEvaluatorConfig()
    if not isinstance(cfg, TrajectoryEvaluatorConfig):
        raise TypeError("config must be a TrajectoryEvaluatorConfig or None")
    if isinstance(peers, (str, bytes)) or not isinstance(peers, Sequence):
        raise TypeError("peers must be a sequence of trajectories")

    if not peers:
        return 0.0

    target_key = _canonical_equivalence_key(target)
    unique_peers: dict[
        tuple[object, ...], ScenarioState | FailureTrajectory | TrajectoryEvaluation
    ] = {}
    for peer in peers:
        peer_key = _canonical_equivalence_key(peer)
        if peer_key == target_key:
            return 0.0
        unique_peers.setdefault(peer_key, peer)

    distances = sorted(
        compute_pairwise_diversity(target, peer, config=cfg) for peer in unique_peers.values()
    )
    return _clamp01(math.fsum(distances) / len(distances))


def collect_search_endpoints(root: SearchNode) -> tuple[tuple[ScenarioState, ...], int]:
    """Collect evaluated ScenarioStates and explicit visit count from a LATS tree.

    Returns (evaluated_states, total_branches_explored). When root has zero
    visits (e.g., max_iterations=0), returns ((), 0).
    """
    if not isinstance(root, SearchNode):
        raise TypeError("root must be a SearchNode")
    if root.visits == 0:
        return (), 0

    endpoints: list[ScenarioState] = []
    stack: list[SearchNode] = [root]
    while stack:
        node = stack.pop()
        if node.evaluations > 0:
            endpoints.append(node.state)
        # An evaluated prefix can later gain children; retain both it and its descendants.
        stack.extend(reversed(node.children))
    return tuple(endpoints), root.visits


class TrajectoryEvaluator:
    """Deterministic, explainable evaluator for ScenarioStates and ScenarioTrees."""

    def __init__(
        self,
        config: TrajectoryEvaluatorConfig | None = None,
        *,
        evidence_store: _EvidenceStoreLike | None = None,
        evidence_items: Mapping[str, EvidenceItem] | Sequence[EvidenceItem] | None = None,
        evidence_lookup: Callable[[str], EvidenceItem | None] | None = None,
        evidence_scorer: (
            Callable[[ScenarioState, tuple[str, ...]], float | EvidenceEvaluation] | None
        ) = None,
    ) -> None:
        if config is not None and not isinstance(config, TrajectoryEvaluatorConfig):
            raise TypeError("config must be a TrajectoryEvaluatorConfig or None")
        if evidence_store is not None and not (
            hasattr(evidence_store, "get_item") and callable(evidence_store.get_item)
        ):
            raise TypeError("evidence_store must provide a callable get_item(item_id) method")
        if evidence_lookup is not None and not callable(evidence_lookup):
            raise TypeError("evidence_lookup must be callable or None")
        if evidence_scorer is not None and not callable(evidence_scorer):
            raise TypeError("evidence_scorer must be callable or None")

        self._config = config if config is not None else TrajectoryEvaluatorConfig()
        self._evidence_store = evidence_store
        self._evidence_lookup = evidence_lookup
        self._evidence_scorer = evidence_scorer
        self._evidence_map = self._build_evidence_map(evidence_items)

    @property
    def config(self) -> TrajectoryEvaluatorConfig:
        return self._config

    @staticmethod
    def _build_evidence_map(
        evidence_items: Mapping[str, EvidenceItem] | Sequence[EvidenceItem] | None,
    ) -> dict[str, EvidenceItem]:
        if evidence_items is None:
            return {}
        if isinstance(evidence_items, (str, bytes)):
            raise TypeError("evidence_items must be a mapping or sequence of EvidenceItem")
        result: dict[str, EvidenceItem] = {}
        if isinstance(evidence_items, Mapping):
            for key, item in evidence_items.items():
                if not isinstance(key, str) or not isinstance(item, EvidenceItem):
                    raise TypeError("evidence_items mapping must map str IDs to EvidenceItem")
                if key != item.id:
                    raise ValueError("evidence_items mapping key must match EvidenceItem.id")
                result[key] = item
            return result
        if isinstance(evidence_items, Sequence):
            for item in evidence_items:
                if not isinstance(item, EvidenceItem):
                    raise TypeError("evidence_items sequence must contain EvidenceItem instances")
                result[item.id] = item
            return result
        raise TypeError("evidence_items must be a mapping or sequence of EvidenceItem")

    def evaluate(
        self,
        state: ScenarioState,
        *,
        persona: Persona | None = None,
        grounding_assessment: GroundingAssessment | None = None,
    ) -> TrajectoryEvaluation:
        """Score a single ScenarioState with full component breakdown and explanation."""
        if not isinstance(state, ScenarioState):
            raise TypeError("state must be a ScenarioState")
        _validate_state_steps(state)
        if persona is not None and not isinstance(persona, Persona):
            raise TypeError("persona must be a Persona or None")
        if grounding_assessment is not None and not isinstance(
            grounding_assessment, GroundingAssessment
        ):
            raise TypeError("grounding_assessment must be a GroundingAssessment or None")

        cfg = self._config
        target_persona = persona if persona is not None else state.persona
        _validate_unit_float_arg(
            target_persona.friction_tolerance, name="persona.friction_tolerance"
        )
        if state.assumption.confidence_score is not None:
            _validate_unit_float_arg(
                state.assumption.confidence_score, name="assumption.confidence_score"
            )

        # Reuse TASK-3.2 PersonaSimulator and create_trajectory_evaluator without duplication.
        simulator = PersonaSimulator(target_persona, weights=cfg.simulator_weights)
        sim_result = simulator.simulate_trajectory(state.steps)
        simulator_lats_score = _validate_unit_float_arg(
            create_trajectory_evaluator(target_persona, weights=cfg.simulator_weights)(state),
            name="simulator_lats_score",
        )

        evidence_eval = self._evaluate_evidence(state, grounding_assessment=grounding_assessment)
        behavioral_risk = self._score_behavioral_risk(state, sim_result)
        severity = self._score_severity(state, sim_result)
        likelihood = self._score_likelihood(state, sim_result, evidence_eval)

        local_score = self._combine_local_score(
            state=state,
            likelihood=likelihood,
            severity=severity,
            behavioral_risk=behavioral_risk,
            evidence_score=evidence_eval.score,
        )

        breakdown = TrajectoryScoreBreakdown(
            likelihood_score=likelihood,
            severity_score=severity,
            behavioral_risk_score=behavioral_risk,
            evidence_score=evidence_eval.score,
            branch_diversity_score=None,
            local_score=local_score,
            final_score=local_score,
            simulator_risk_score=_clamp01(sim_result.risk_score),
            simulator_lats_score=simulator_lats_score,
            policy_version=cfg.policy_version,
        )

        explanation = self._format_state_explanation(state, breakdown, evidence_eval, sim_result)
        return TrajectoryEvaluation(
            state=state,
            is_terminal=state.terminal_outcome is not None,
            has_steps=bool(state.steps),
            breakdown=breakdown,
            evidence=evidence_eval,
            simulation=sim_result,
            explanation=explanation,
            policy_version=cfg.policy_version,
        )

    def __call__(self, state: ScenarioState) -> float:
        """Return a finite LATS risk scalar in [0.0, 1.0] for a single ScenarioState."""
        return float(self.evaluate(state).breakdown.final_score)

    def as_lats_evaluator(
        self, *, persona: Persona | None = None
    ) -> Callable[[ScenarioState], float]:
        """Return a state-local evaluator callback compatible with LATSSearch."""
        if persona is not None and not isinstance(persona, Persona):
            raise TypeError("persona must be a Persona or None")

        def evaluate_for_lats(state: ScenarioState) -> float:
            return float(self.evaluate(state, persona=persona).breakdown.final_score)

        return evaluate_for_lats

    def to_failure_trajectory(
        self,
        state_or_eval: ScenarioState | TrajectoryEvaluation,
        *,
        title: str | None = None,
        grounding_assessment: GroundingAssessment | None = None,
    ) -> FailureTrajectory:
        """Convert a confirmed terminal ScenarioState (or evaluation) to FailureTrajectory.

        Incomplete paths (terminal_outcome is None) and empty-step paths are
        rejected without fabricating outcomes or scores. All input fields
        (assumption ID, steps, terminal outcome, evidence IDs) are preserved
        verbatim.
        """
        if isinstance(state_or_eval, TrajectoryEvaluation):
            if grounding_assessment is not None:
                raise ValueError(
                    "cannot supply grounding_assessment when converting an existing "
                    "TrajectoryEvaluation"
                )
            evaluation = state_or_eval
            state = evaluation.state
        elif isinstance(state_or_eval, ScenarioState):
            state = state_or_eval
            evaluation = self.evaluate(state, grounding_assessment=grounding_assessment)
        else:
            raise TypeError("state_or_eval must be a ScenarioState or TrajectoryEvaluation")

        if state.terminal_outcome is None:
            raise ValueError(
                "cannot construct FailureTrajectory from an incomplete path "
                "(terminal_outcome is None)"
            )
        if not state.steps:
            raise ValueError("cannot construct FailureTrajectory from an empty-step trajectory")

        if title is not None:
            if not isinstance(title, str) or not title.strip():
                raise ValueError("title override must be a non-empty string")
            resolved_title = title.strip()
        else:
            resolved_title = build_trajectory_title(state)

        return FailureTrajectory(
            id=build_trajectory_id(state),
            trigger_assumption_id=state.assumption.id,
            title=resolved_title,
            steps=state.steps,
            terminal_outcome=state.terminal_outcome,
            severity=evaluation.breakdown.severity_score,
            plausibility_score=evaluation.breakdown.likelihood_score,
            supporting_evidence_ids=state.supporting_evidence_ids,
        )

    def build_scenario_tree(
        self,
        product_id: str,
        candidates: Sequence[ScenarioState | SearchNode | TrajectoryEvaluation],
        *,
        total_branches_explored: int,
        grounding_assessments: Mapping[str, GroundingAssessment] | None = None,
    ) -> ScenarioTreeEvaluation:
        """Aggregate evaluated terminal candidates into a deduplicated ScenarioTree.

        Excludes incomplete paths, deduplicates canonically equivalent branches
        deterministically, retains materially distinct branches, computes branch
        diversity across retained peers, and sets total_branches_explored from
        explicit search metadata.
        """
        if not isinstance(product_id, str) or not product_id.strip():
            raise ValueError("product_id must be a non-empty string")
        if isinstance(candidates, (str, bytes)) or not isinstance(candidates, Sequence):
            raise TypeError(
                "candidates must be a sequence of ScenarioState, SearchNode, or TrajectoryEvaluation"
            )
        _validate_strict_nonnegative_int(total_branches_explored)
        if grounding_assessments is not None and not isinstance(grounding_assessments, Mapping):
            raise TypeError("grounding_assessments must be a mapping or None")

        cfg = self._config
        evaluated_terminals: list[TrajectoryEvaluation] = []
        excluded_incomplete_count = 0

        for candidate in candidates:
            ev = self._coerce_candidate_evaluation(candidate, grounding_assessments)
            if ev.state.assumption.product_id != product_id:
                raise ValueError("candidate assumption.product_id must match product_id")
            if not ev.is_terminal or not ev.has_steps:
                excluded_incomplete_count += 1
                continue
            evaluated_terminals.append(ev)

        # Deterministic deduplication keeping the best-supported/highest-scoring representative.
        dedup_map: dict[tuple[object, ...], TrajectoryEvaluation] = {}
        deduplicated_count = 0
        for ev in evaluated_terminals:
            key = _canonical_equivalence_key(ev)
            if key not in dedup_map:
                dedup_map[key] = ev
            else:
                deduplicated_count += 1
                if self._candidate_rank_key(ev) < self._candidate_rank_key(dedup_map[key]):
                    dedup_map[key] = ev

        retained_local = sorted(dedup_map.values(), key=lambda ev: build_trajectory_id(ev.state))
        retained_with_diversity: list[TrajectoryEvaluation] = []

        for idx, ev in enumerate(retained_local):
            peers = [other for j, other in enumerate(retained_local) if j != idx]
            diversity = compute_branch_diversity(ev, peers, config=cfg)
            updated_final = _clamp01(
                (1.0 - cfg.branch_diversity_weight) * ev.breakdown.local_score
                + cfg.branch_diversity_weight * diversity
            )
            new_breakdown = TrajectoryScoreBreakdown(
                likelihood_score=ev.breakdown.likelihood_score,
                severity_score=ev.breakdown.severity_score,
                behavioral_risk_score=ev.breakdown.behavioral_risk_score,
                evidence_score=ev.breakdown.evidence_score,
                branch_diversity_score=diversity,
                local_score=ev.breakdown.local_score,
                final_score=updated_final,
                simulator_risk_score=ev.breakdown.simulator_risk_score,
                simulator_lats_score=ev.breakdown.simulator_lats_score,
                policy_version=cfg.policy_version,
            )
            updated_ev = TrajectoryEvaluation(
                state=ev.state,
                is_terminal=ev.is_terminal,
                has_steps=ev.has_steps,
                breakdown=new_breakdown,
                evidence=ev.evidence,
                simulation=ev.simulation,
                explanation=(
                    f"{ev.explanation} Peer branch diversity={diversity:.2f}; "
                    f"tree-adjusted final={updated_final:.2f}."
                ),
                policy_version=cfg.policy_version,
            )
            retained_with_diversity.append(updated_ev)

        # Deterministic sort order independent of input ordering or hash seed.
        retained_with_diversity.sort(
            key=lambda ev: (
                -ev.breakdown.final_score,
                -ev.breakdown.severity_score,
                -ev.breakdown.likelihood_score,
                build_trajectory_id(ev.state),
            )
        )

        trajectories = tuple(self.to_failure_trajectory(ev) for ev in retained_with_diversity)
        tree = ScenarioTree(
            root_product_id=product_id,
            trajectories=trajectories,
            total_branches_explored=total_branches_explored,
        )

        if retained_with_diversity:
            overall_diversity = _clamp01(
                sum(ev.breakdown.branch_diversity_score or 0.0 for ev in retained_with_diversity)
                / len(retained_with_diversity)
            )
            mean_score = _clamp01(
                sum(ev.breakdown.final_score for ev in retained_with_diversity)
                / len(retained_with_diversity)
            )
        else:
            overall_diversity = 0.0
            mean_score = 0.0

        summary = (
            f"Retained {len(trajectories)} distinct terminal failure trajectories "
            f"(excluded {excluded_incomplete_count} incomplete, deduplicated "
            f"{deduplicated_count} equivalent branches; explored={total_branches_explored}, "
            f"diversity={overall_diversity:.2f}, mean_score={mean_score:.2f})."
        )
        return ScenarioTreeEvaluation(
            tree=tree,
            evaluations=tuple(retained_with_diversity),
            overall_diversity_score=overall_diversity,
            mean_trajectory_score=mean_score,
            excluded_incomplete_count=excluded_incomplete_count,
            deduplicated_count=deduplicated_count,
            policy_version=cfg.policy_version,
            explanation=summary,
        )

    def build_scenario_tree_from_search(
        self,
        product_id: str,
        search: LATSSearch,
        *,
        grounding_assessments: Mapping[str, GroundingAssessment] | None = None,
    ) -> ScenarioTreeEvaluation:
        """Build a ScenarioTreeEvaluation directly from a completed LATSSearch."""
        if not isinstance(search, LATSSearch):
            raise TypeError("search must be a LATSSearch instance")
        if search.root is None:
            raise ValueError("search has not been executed yet (search.root is None)")
        endpoints, total_explored = collect_search_endpoints(search.root)
        return self.build_scenario_tree(
            product_id,
            endpoints,
            total_branches_explored=total_explored,
            grounding_assessments=grounding_assessments,
        )

    def _coerce_candidate_evaluation(
        self,
        candidate: ScenarioState | SearchNode | TrajectoryEvaluation,
        grounding_assessments: Mapping[str, GroundingAssessment] | None,
    ) -> TrajectoryEvaluation:
        if isinstance(candidate, TrajectoryEvaluation):
            _validate_state_steps(candidate.state)
            if candidate.is_terminal != (candidate.state.terminal_outcome is not None):
                raise ValueError(
                    "TrajectoryEvaluation.is_terminal disagrees with state.terminal_outcome"
                )
            if candidate.has_steps != bool(candidate.state.steps):
                raise ValueError("TrajectoryEvaluation.has_steps disagrees with state.steps")
            return candidate
        if isinstance(candidate, SearchNode):
            state = candidate.state
        elif isinstance(candidate, ScenarioState):
            state = candidate
        else:
            raise TypeError("candidate must be ScenarioState, SearchNode, or TrajectoryEvaluation")
        assessment = (
            grounding_assessments.get(state.assumption.id)
            if grounding_assessments is not None
            else None
        )
        return self.evaluate(state, grounding_assessment=assessment)

    @staticmethod
    def _candidate_rank_key(ev: TrajectoryEvaluation) -> tuple[float, int, float, str]:
        return (
            -ev.breakdown.local_score,
            -ev.evidence.independent_source_count,
            -ev.evidence.score,
            build_trajectory_id(ev.state),
        )

    def _resolve_evidence_item(
        self,
        item_id: str,
        grounding_map: Mapping[str, EvidenceItem],
    ) -> EvidenceItem | None:
        if item_id in self._evidence_map:
            return self._evidence_map[item_id]
        if item_id in grounding_map:
            return grounding_map[item_id]
        if self._evidence_lookup is not None:
            found = self._evidence_lookup(item_id)
            if found is not None:
                if not isinstance(found, EvidenceItem):
                    raise TypeError("evidence_lookup must return EvidenceItem or None")
                if found.id != item_id:
                    raise ValueError("evidence_lookup returned an item with a different ID")
                return found
        if self._evidence_store is not None:
            found = self._evidence_store.get_item(item_id)
            if found is not None:
                if not isinstance(found, EvidenceItem):
                    raise TypeError("evidence_store.get_item must return EvidenceItem or None")
                if found.id != item_id:
                    raise ValueError("evidence_store.get_item returned an item with a different ID")
                return found
        return None

    def _evaluate_evidence(
        self,
        state: ScenarioState,
        *,
        grounding_assessment: GroundingAssessment | None = None,
    ) -> EvidenceEvaluation:
        unique_ids = tuple(dict.fromkeys(state.supporting_evidence_ids))
        raw_cited_count = len(state.supporting_evidence_ids)

        if self._evidence_scorer is not None:
            custom_result = self._evidence_scorer(state, unique_ids)
            if isinstance(custom_result, EvidenceEvaluation):
                return custom_result
            custom_score = _validate_unit_float_arg(custom_result, name="evidence_scorer output")
            has_missing = len(unique_ids) == 0
            return EvidenceEvaluation(
                cited_evidence_ids=unique_ids,
                raw_cited_count=raw_cited_count,
                resolved_evidence_ids=unique_ids if not has_missing else (),
                unresolved_evidence_ids=(),
                independent_source_count=0,
                grounding_level=(
                    GroundingLevel.NO_EVIDENCE_FOUND
                    if has_missing or custom_score == 0.0
                    else GroundingLevel.ANECDOTAL
                ),
                status=(
                    EvidenceSupportStatus.MISSING if has_missing else EvidenceSupportStatus.VERIFIED
                ),
                has_missing_evidence=has_missing,
                score=custom_score,
                notes=(
                    "Missing supporting evidence IDs."
                    if has_missing
                    else f"Evidence score ({custom_score:.2f}) provided by injected scorer."
                ),
            )

        grounding_map: dict[str, EvidenceItem] = {}
        if grounding_assessment is not None:
            for item in grounding_assessment.evidence_items:
                grounding_map[item.id] = item

        resolved_items: list[EvidenceItem] = []
        resolved_ids: list[str] = []
        unresolved_ids: list[str] = []

        if unique_ids:
            for item_id in unique_ids:
                resolved = self._resolve_evidence_item(item_id, grounding_map)
                if resolved is not None:
                    resolved_items.append(resolved)
                    resolved_ids.append(item_id)
                else:
                    unresolved_ids.append(item_id)
        elif grounding_assessment is not None and grounding_assessment.evidence_items:
            # Explicit GroundingAssessment supplied when state cites no raw IDs.
            resolved_items = list(grounding_assessment.evidence_items)
            resolved_ids = [item.id for item in resolved_items]

        if not resolved_items:
            if not unique_ids:
                return EvidenceEvaluation(
                    cited_evidence_ids=(),
                    raw_cited_count=0,
                    resolved_evidence_ids=(),
                    unresolved_evidence_ids=(),
                    independent_source_count=0,
                    grounding_level=GroundingLevel.NO_EVIDENCE_FOUND,
                    status=EvidenceSupportStatus.MISSING,
                    has_missing_evidence=True,
                    score=0.0,
                    notes="Missing empirical evidence: no supporting evidence IDs attached.",
                )
            return EvidenceEvaluation(
                cited_evidence_ids=unique_ids,
                raw_cited_count=raw_cited_count,
                resolved_evidence_ids=(),
                unresolved_evidence_ids=tuple(unresolved_ids),
                independent_source_count=0,
                grounding_level=GroundingLevel.NO_EVIDENCE_FOUND,
                status=EvidenceSupportStatus.UNVERIFIED,
                has_missing_evidence=True,
                score=0.0,
                notes=(
                    f"{len(unresolved_ids)} cited evidence ID(s) could not be verified "
                    "against an evidence store or grounding assessment."
                ),
            )

        for item in resolved_items:
            _validate_unit_float_arg(item.relevance_score, name="evidence.relevance_score")

        # Deduplicate resolved items by canonical source fingerprint via Sprint-2 grounding.
        assessment, _, _ = evaluate_grounding(state.assumption, resolved_items)
        distinct_sources = assessment.evidence_items

        # Ensure fingerprint deduplication even if an item lacked a fingerprint.
        by_fp: dict[str, EvidenceItem] = {}
        for item in distinct_sources:
            fp = item.source_fingerprint or calculate_source_fingerprint(
                item.source_reference, item.content
            )
            if fp not in by_fp or item.relevance_score > by_fp[fp].relevance_score:
                by_fp[fp] = item
        independent_items = list(by_fp.values())

        vuln_sources = [
            e for e in independent_items if e.direction == EvidenceDirection.SUPPORTS_VULNERABILITY
        ]
        feas_sources = [
            e for e in independent_items if e.direction == EvidenceDirection.SUPPORTS_FEASIBILITY
        ]
        contra_sources = [
            e for e in independent_items if e.direction == EvidenceDirection.CONTRADICTORY
        ]
        neutral_sources = [e for e in independent_items if e.direction == EvidenceDirection.NEUTRAL]

        cfg = self._config
        n_vuln = len(vuln_sources)
        n_feas = len(feas_sources)
        n_contra = len(contra_sources)
        n_neutral = len(neutral_sources)

        if n_vuln > 0:
            mean_vuln_rel = sum(e.relevance_score for e in vuln_sources) / n_vuln
            coverage = 1.0 - (1.0 - cfg.single_source_evidence_factor) ** n_vuln
            raw_support = mean_vuln_rel * coverage
            penalty_denom = (
                n_vuln
                + cfg.contradiction_penalty_weight * n_contra
                + cfg.feasibility_penalty_weight * n_feas
            )
            agreement = n_vuln / penalty_denom if penalty_denom > 0.0 else 0.0
            evidence_score = _clamp01(raw_support * agreement)
        elif n_neutral > 0 and n_feas == 0 and n_contra == 0:
            mean_neutral_rel = sum(e.relevance_score for e in neutral_sources) / n_neutral
            evidence_score = _clamp01(cfg.neutral_evidence_factor * mean_neutral_rel)
        else:
            # Evidence only supports feasibility or is unresolvedly contradictory.
            evidence_score = 0.0

        has_missing = bool(unresolved_ids)
        if unresolved_ids:
            status = EvidenceSupportStatus.PARTIAL
        else:
            status = EvidenceSupportStatus.VERIFIED

        note_parts = [
            (
                f"{len(independent_items)} independent source(s) resolved "
                f"(vuln={n_vuln}, feas={n_feas}, contra={n_contra}, neutral={n_neutral}; "
                f"level={assessment.grounding_level.value})"
            )
        ]
        if not unique_ids:
            note_parts.append("sourced from explicit GroundingAssessment (state cited 0 IDs)")
        if raw_cited_count > len(unique_ids):
            note_parts.append(
                f"{raw_cited_count - len(unique_ids)} duplicate evidence ID(s) collapsed"
            )
        if unresolved_ids:
            note_parts.append(f"{len(unresolved_ids)} cited ID(s) unresolved/missing")

        return EvidenceEvaluation(
            cited_evidence_ids=unique_ids,
            raw_cited_count=raw_cited_count,
            resolved_evidence_ids=tuple(resolved_ids),
            unresolved_evidence_ids=tuple(unresolved_ids),
            independent_source_count=len(independent_items),
            vulnerability_source_count=n_vuln,
            feasibility_source_count=n_feas,
            contradictory_source_count=n_contra,
            neutral_source_count=n_neutral,
            grounding_level=assessment.grounding_level,
            status=status,
            has_missing_evidence=has_missing,
            score=evidence_score,
            notes="; ".join(note_parts) + ".",
        )

    def _score_behavioral_risk(
        self, state: ScenarioState, sim_result: TrajectorySimulationResult
    ) -> float:
        if not state.steps:
            return 0.0
        cfg = self._config
        sim_risk = _clamp01(sim_result.risk_score)
        action_risk = cfg.behavioral_action_risks.for_action(sim_result.final_action)
        return _clamp01(
            cfg.simulator_risk_subweight * sim_risk + cfg.behavioral_action_subweight * action_risk
        )

    def _score_severity(
        self, state: ScenarioState, sim_result: TrajectorySimulationResult
    ) -> float:
        if not state.steps and state.terminal_outcome is None:
            return 0.0
        cfg = self._config
        outcome_sev = cfg.terminal_outcome_severity.for_outcome(state.terminal_outcome)
        criticality_sev = cfg.criticality_weights.for_priority(state.assumption.criticality)
        behavioral_sev = _clamp01(sim_result.risk_score) if state.steps else 0.0
        return _clamp01(
            cfg.outcome_severity_subweight * outcome_sev
            + cfg.behavioral_severity_subweight * behavioral_sev
            + cfg.criticality_severity_subweight * criticality_sev
        )

    def _score_likelihood(
        self,
        state: ScenarioState,
        sim_result: TrajectorySimulationResult,
        evidence_eval: EvidenceEvaluation,
    ) -> float:
        if not state.steps:
            return 0.0

        cfg = self._config
        assumption_prior = cfg.status_priors.for_assumption(
            state.assumption.status, state.assumption.confidence_score
        )

        # Penalize repeated identical steps structurally without keyword inspection.
        unique_steps = len({_step_signature(step) for step in state.steps})
        step_uniqueness = unique_steps / len(state.steps)
        sim_risk = _clamp01(sim_result.risk_score)

        if state.terminal_outcome is None:
            rw = cfg.incomplete_coherence_risk_weight
            alignment = rw * sim_risk + (1.0 - rw) * step_uniqueness
        elif sim_result.terminal_outcome == state.terminal_outcome:
            alignment = 1.0
        elif sim_result.terminal_outcome is not None:
            alignment = cfg.behavioral_outcome_alignment_floor
        elif state.terminal_outcome in (
            TerminalOutcome.TRUST_EROSION,
            TerminalOutcome.USER_CHURN_OR_DISUSE,
        ):
            # Behavioral terminal claims must be backed by actual persona behavioral decay.
            alignment = sim_risk
        else:
            floor = cfg.nonbehavioral_outcome_alignment_floor
            alignment = floor + (1.0 - floor) * sim_risk

        coherence = _clamp01(step_uniqueness * alignment)
        return _clamp01(
            cfg.evidence_plausibility_subweight * evidence_eval.score
            + cfg.assumption_prior_subweight * assumption_prior
            + cfg.coherence_plausibility_subweight * coherence
        )

    def _combine_local_score(
        self,
        *,
        state: ScenarioState,
        likelihood: float,
        severity: float,
        behavioral_risk: float,
        evidence_score: float,
    ) -> float:
        cfg = self._config
        if not state.steps and state.terminal_outcome is None:
            return 0.0

        raw_composite = _clamp01(
            cfg.likelihood_weight * likelihood
            + cfg.severity_weight * severity
            + cfg.behavioral_risk_weight * behavioral_risk
            + cfg.evidence_weight * evidence_score
        )
        if state.terminal_outcome is None:
            return _clamp01(cfg.incomplete_score_cap * raw_composite)
        return raw_composite

    @staticmethod
    def _format_state_explanation(
        state: ScenarioState,
        breakdown: TrajectoryScoreBreakdown,
        evidence: EvidenceEvaluation,
        sim_result: TrajectorySimulationResult,
    ) -> str:
        status_label = (
            f"Terminal({state.terminal_outcome.value})"
            if state.terminal_outcome is not None
            else "Incomplete(no terminal outcome)"
        )
        step_note = (
            f"{len(state.steps)} step(s), action={sim_result.final_action.value}"
            if state.steps
            else "0 steps (empty trajectory)"
        )
        return (
            f"[{breakdown.policy_version}] {status_label}; {step_note}; "
            f"score={breakdown.final_score:.2f} "
            f"(likelihood={breakdown.likelihood_score:.2f}, "
            f"severity={breakdown.severity_score:.2f}, "
            f"behavioral={breakdown.behavioral_risk_score:.2f}, "
            f"evidence={breakdown.evidence_score:.2f}, "
            f"diversity=N/A without peers). "
            f"Evidence [{evidence.status.value}]: {evidence.notes}"
        )
