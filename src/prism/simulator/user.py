"""Dynamic persona behavioral simulation engine.

Models how a human persona responds across a multi-step failure trajectory,
accounting for cumulative cognitive load, physical friction, expectation
mismatches, and trust decay.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from enum import Enum
from typing import TYPE_CHECKING

from pydantic import Field

from prism.contracts.base import PrismContract
from prism.contracts.product import Persona
from prism.contracts.scenario import FailureStep, TerminalOutcome

if TYPE_CHECKING:
    from prism.explorer.tree import ScenarioState

MAX_CONSECUTIVE_FAILURES = 1_000


class BehavioralAction(str, Enum):
    """Discrete user behavioral reactions to friction and failure."""

    CONTINUE = "CONTINUE"
    RETRY = "RETRY"
    SEEK_HELP = "SEEK_HELP"
    SWITCH_CHANNEL = "SWITCH_CHANNEL"
    ABANDON = "ABANDON"
    ESCALATE = "ESCALATE"


class UserBehavioralState(PrismContract):
    """Immutable behavioral state of a user persona during failure simulation."""

    cognitive_load: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Compounding complexity, memory burden, and ambiguity in [0.0, 1.0].",
    )
    physical_friction: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Cumulative physical effort and manual workarounds in [0.0, 1.0].",
    )
    trust_level: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Trust level in [0.0, 1.0] (1.0 = full trust, 0.0 = complete trust collapse).",
    )
    consecutive_failures: int = Field(
        default=0,
        ge=0,
        le=MAX_CONSECUTIVE_FAILURES,
        description="Tracks repeated or compounding friction events.",
    )
    active_outcome: BehavioralAction = Field(
        default=BehavioralAction.CONTINUE,
        description="Current user behavioral disposition.",
    )

    @classmethod
    def from_persona(cls, persona: Persona) -> UserBehavioralState:
        """Initialize baseline behavioral state from a user persona."""
        if not isinstance(persona, Persona):
            raise TypeError("persona must be an instance of Persona")
        return cls(
            cognitive_load=0.0,
            physical_friction=0.0,
            trust_level=1.0,
            consecutive_failures=0,
            active_outcome=BehavioralAction.CONTINUE,
        )


class StepSimulationResult(PrismContract):
    """Result of simulating one step in a failure chain."""

    prior_state: UserBehavioralState
    next_state: UserBehavioralState
    step: FailureStep
    delta_cognitive_load: float = Field(allow_inf_nan=False)
    delta_physical_friction: float = Field(allow_inf_nan=False)
    delta_trust: float = Field(allow_inf_nan=False)
    action: BehavioralAction
    explanation: str
    breached_outcome: TerminalOutcome | None = None


class TrajectorySimulationResult(PrismContract):
    """Result of simulating an entire multi-step failure trajectory."""

    persona: Persona
    initial_state: UserBehavioralState
    final_state: UserBehavioralState
    step_results: tuple[StepSimulationResult, ...] = Field(default_factory=tuple)
    terminal_outcome: TerminalOutcome | None = None
    risk_score: float = Field(ge=0.0, le=1.0)
    explanations: tuple[str, ...] = Field(default_factory=tuple)

    @property
    def final_action(self) -> BehavioralAction:
        return self.final_state.active_outcome

    @property
    def is_terminal(self) -> bool:
        return self.terminal_outcome is not None


def _clamp(val: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, val))


def _detect_step_physical_effort(step: FailureStep) -> float:
    text = (
        f"{step.event_description} {step.direct_consequence} {step.emotional_or_friction_impact}"
    ).casefold()
    physical_keywords = (
        "walk",
        "stair",
        "trip",
        "carry",
        "travel",
        "physical",
        "manual",
        "stand",
        "heavy",
        "basement",
        "wasted trip",
        "drive",
        "deliver",
        "fetch",
        "climb",
        "transit",
        "distance",
    )
    if any(kw in text for kw in physical_keywords):
        return 0.25
    return 0.10


def _detect_base_complexity(step: FailureStep) -> float:
    text = (
        f"{step.event_description} {step.direct_consequence} {step.emotional_or_friction_impact}"
    ).casefold()
    complexity_keywords = (
        "confus",
        "ambigu",
        "unclear",
        "complex",
        "mislead",
        "error",
        "stale",
        "unexpected",
        "surprise",
        "mismatch",
        "latency",
        "dropout",
        "glitch",
        "crash",
        "freeze",
        "retry",
        "inconsistent",
    )
    if any(kw in text for kw in complexity_keywords):
        return 0.20
    return 0.10


def _detect_severity_weight(step: FailureStep) -> float:
    text = (
        f"{step.event_description} {step.direct_consequence} {step.emotional_or_friction_impact}"
    ).casefold()
    high_severity_keywords = (
        "severe",
        "catastroph",
        "critical",
        "fatal",
        "dangerous",
        "emergency",
        "collapse",
        "erosion",
        "complete loss",
        "harm",
        "toxic",
    )
    low_severity_keywords = ("minor", "slight", "trivial", "momentary", "annoyance")
    if any(kw in text for kw in high_severity_keywords):
        return 1.50
    if any(kw in text for kw in low_severity_keywords):
        return 0.50
    return 1.00


def _determine_behavioral_action(
    trust: float,
    friction: float,
    load: float,
    consecutive_failures: int,
    tolerance: float,
) -> BehavioralAction:
    # 1. ESCALATE: complete or near trust collapse, extreme consecutive failures, or critical churn
    if trust <= 0.20 or (trust <= 0.25 and consecutive_failures >= 3):
        return BehavioralAction.ESCALATE

    # 2. ABANDON: near collapse or unbearable combined load. This terminal disposition
    # must dominate intermediate coping actions such as switching channels.
    if trust <= 0.35 or consecutive_failures >= 3 or (friction + load >= 1.5):
        return BehavioralAction.ABANDON

    # 3. SWITCH_CHANNEL: significant physical friction relative to persona tolerance
    # User falls back to an analog workaround (e.g. walking down stairs instead of using the app)
    friction_threshold = max(0.30, tolerance)
    if (friction >= friction_threshold and friction >= load and trust <= 0.75) or (
        friction >= 0.50 and friction >= load and trust <= 0.70
    ):
        return BehavioralAction.SWITCH_CHANNEL

    # 4. SEEK_HELP: elevated cognitive load / confusion / ambiguity
    if load >= 0.50 and load > friction and trust >= 0.35:
        return BehavioralAction.SEEK_HELP

    # 5. RETRY: moderate friction or load while trust is still maintained
    if consecutive_failures >= 1 and trust >= 0.50:
        return BehavioralAction.RETRY
    if (friction >= 0.20 or load >= 0.20) and trust >= 0.60:
        return BehavioralAction.RETRY

    # 6. CONTINUE: normal usage despite minor or negligible friction
    return BehavioralAction.CONTINUE


def simulate_step(
    prior_state: UserBehavioralState,
    step: FailureStep,
    persona: Persona,
    *,
    base_complexity: float | None = None,
    step_physical_effort: float | None = None,
    severity_weight: float | None = None,
    is_mitigation: bool | None = None,
    recovery_amount: float = 0.20,
) -> StepSimulationResult:
    """Transition user behavioral state across an individual failure or recovery step."""
    if not isinstance(prior_state, UserBehavioralState):
        raise TypeError("prior_state must be a UserBehavioralState")
    if not isinstance(step, FailureStep):
        raise TypeError("step must be a FailureStep")
    if not isinstance(persona, Persona):
        raise TypeError("persona must be a Persona")
    if is_mitigation is not None and not isinstance(is_mitigation, bool):
        raise TypeError("is_mitigation must be a boolean or None")

    for name, val in (
        ("base_complexity", base_complexity),
        ("step_physical_effort", step_physical_effort),
        ("severity_weight", severity_weight),
        ("recovery_amount", recovery_amount),
    ):
        if val is not None and (
            isinstance(val, bool)
            or not isinstance(val, (int, float))
            or not math.isfinite(val)
            or val < 0
        ):
            raise ValueError(f"{name} must be a finite non-negative number")

    # Recovery is a privileged transition. Free text cannot verify that a mitigation
    # actually succeeded, so callers must explicitly opt in with is_mitigation=True.
    effective_is_mitigation = is_mitigation is True

    if effective_is_mitigation:
        # Justified Trust Recovery: Allowed only on successful mitigation/apology/recovery
        delta_trust = min(1.0 - prior_state.trust_level, recovery_amount)
        new_trust = _clamp(prior_state.trust_level + delta_trust)

        delta_cognitive_load = -min(prior_state.cognitive_load, recovery_amount)
        new_cognitive_load = _clamp(prior_state.cognitive_load + delta_cognitive_load)

        delta_physical_friction = -min(prior_state.physical_friction, recovery_amount)
        new_physical_friction = _clamp(prior_state.physical_friction + delta_physical_friction)

        new_consecutive_failures = 0
    else:
        # Failure Step Transition
        eff_complexity = (
            base_complexity if base_complexity is not None else _detect_base_complexity(step)
        )
        eff_effort = (
            step_physical_effort
            if step_physical_effort is not None
            else _detect_step_physical_effort(step)
        )
        eff_severity = (
            severity_weight if severity_weight is not None else _detect_severity_weight(step)
        )

        # 1. Cognitive Load Transition:
        # delta_L = base_complexity * (1.0 + 0.25 * consecutive_failures)
        try:
            delta_cognitive_load = eff_complexity * (1.0 + 0.25 * prior_state.consecutive_failures)
        except OverflowError as exc:
            raise ValueError("cognitive-load transition exceeds supported numeric range") from exc
        if not math.isfinite(delta_cognitive_load):
            raise ValueError("cognitive-load transition exceeds supported numeric range")
        new_cognitive_load = _clamp(prior_state.cognitive_load + delta_cognitive_load)

        # 2. Physical Friction Transition:
        # delta_F = step_physical_effort / max(0.1, persona.friction_tolerance)
        tolerance_denom = max(0.1, persona.friction_tolerance)
        delta_physical_friction = eff_effort / tolerance_denom
        if not math.isfinite(delta_physical_friction):
            raise ValueError("physical-friction transition exceeds supported numeric range")
        new_physical_friction = _clamp(prior_state.physical_friction + delta_physical_friction)

        # 3. Trust Decay Transition (Nonlinear compounding):
        # delta_T = -(severity_weight * delta_F + 0.5 * delta_L) * (1.2 ** consecutive_failures)
        try:
            compounding_factor = 1.2**prior_state.consecutive_failures
            raw_decay = (
                eff_severity * delta_physical_friction + 0.5 * delta_cognitive_load
            ) * compounding_factor
        except OverflowError as exc:
            raise ValueError("trust-decay transition exceeds supported numeric range") from exc
        if not math.isfinite(raw_decay):
            raise ValueError("trust-decay transition exceeds supported numeric range")
        delta_trust = -raw_decay

        # Justified Trust Recovery Rule:
        # Trust recovery is strictly forbidden during a failure step
        delta_trust = min(delta_trust, 0.0)
        new_trust = _clamp(min(prior_state.trust_level, prior_state.trust_level + delta_trust))

        new_consecutive_failures = min(
            MAX_CONSECUTIVE_FAILURES, prior_state.consecutive_failures + 1
        )

    action = _determine_behavioral_action(
        trust=new_trust,
        friction=new_physical_friction,
        load=new_cognitive_load,
        consecutive_failures=new_consecutive_failures,
        tolerance=persona.friction_tolerance,
    )

    breached_outcome: TerminalOutcome | None = None
    if new_trust <= 0.20:
        breached_outcome = TerminalOutcome.TRUST_EROSION
    elif action == BehavioralAction.ABANDON and new_consecutive_failures >= 3:
        breached_outcome = TerminalOutcome.USER_CHURN_OR_DISUSE
    elif new_physical_friction >= 0.90 and new_trust <= 0.35:
        breached_outcome = TerminalOutcome.OPERATIONAL_BOTTLENECK

    next_state = UserBehavioralState(
        cognitive_load=new_cognitive_load,
        physical_friction=new_physical_friction,
        trust_level=new_trust,
        consecutive_failures=new_consecutive_failures,
        active_outcome=action,
    )

    explanation = (
        f"Step {step.step_number} [{step.actor}]: "
        f"Cognitive load {prior_state.cognitive_load:.2f} -> {new_cognitive_load:.2f} ({delta_cognitive_load:+.2f}), "
        f"Physical friction {prior_state.physical_friction:.2f} -> {new_physical_friction:.2f} ({delta_physical_friction:+.2f}), "
        f"Trust {prior_state.trust_level:.2f} -> {new_trust:.2f} ({delta_trust:+.2f}). "
        f"Disposition: {action.value}."
    )
    if breached_outcome is not None:
        explanation += f" Threshold breached: {breached_outcome.value}."

    return StepSimulationResult(
        prior_state=prior_state,
        next_state=next_state,
        step=step,
        delta_cognitive_load=delta_cognitive_load,
        delta_physical_friction=delta_physical_friction,
        delta_trust=delta_trust,
        action=action,
        explanation=explanation,
        breached_outcome=breached_outcome,
    )


def simulate_trajectory(
    persona: Persona,
    steps: Sequence[FailureStep],
    *,
    initial_state: UserBehavioralState | None = None,
    weights: tuple[float, float, float] = (0.5, 0.3, 0.2),
) -> TrajectorySimulationResult:
    """Sequentially fold simulate_step over a multi-step failure chain."""
    if not isinstance(persona, Persona):
        raise TypeError("persona must be an instance of Persona")
    if isinstance(steps, (str, bytes)) or not isinstance(steps, Sequence):
        raise TypeError("steps must be a sequence of FailureStep")

    state = (
        initial_state if initial_state is not None else UserBehavioralState.from_persona(persona)
    )
    if not isinstance(state, UserBehavioralState):
        raise TypeError("initial_state must be a UserBehavioralState")

    step_results: list[StepSimulationResult] = []
    explanations: list[str] = []
    terminal_outcome: TerminalOutcome | None = None

    for step in steps:
        res = simulate_step(state, step, persona)
        step_results.append(res)
        explanations.append(res.explanation)
        state = res.next_state
        if res.breached_outcome is not None and terminal_outcome is None:
            terminal_outcome = res.breached_outcome
            break

    wt, wf, wl = _validate_and_normalize_weights(weights)
    base_risk = (
        wt * (1.0 - state.trust_level) + wf * state.physical_friction + wl * state.cognitive_load
    )
    base_risk = _clamp(base_risk)

    return TrajectorySimulationResult(
        persona=persona,
        initial_state=step_results[0].prior_state if step_results else state,
        final_state=state,
        step_results=tuple(step_results),
        terminal_outcome=terminal_outcome,
        risk_score=base_risk,
        explanations=tuple(explanations),
    )


def _validate_and_normalize_weights(
    weights: tuple[float, float, float],
) -> tuple[float, float, float]:
    if not isinstance(weights, tuple) or len(weights) != 3:
        raise TypeError("weights must be a tuple of 3 numbers (wt, wf, wl)")
    for w in weights:
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w) or w < 0:
            raise ValueError("weights must be finite non-negative numbers")
    total = sum(weights)
    if not math.isfinite(total) or total <= 0:
        raise ValueError("sum of weights must be finite and positive")
    return (weights[0] / total, weights[1] / total, weights[2] / total)


def create_trajectory_evaluator(
    persona: Persona | None = None,
    *,
    weights: tuple[float, float, float] = (0.5, 0.3, 0.2),
) -> Callable[[ScenarioState], float]:
    """Create a ScenarioState risk evaluator adapter for LATSSearch."""
    from prism.explorer.tree import ScenarioState

    if persona is not None and not isinstance(persona, Persona):
        raise TypeError("persona must be an instance of Persona or None")
    wt, wf, wl = _validate_and_normalize_weights(weights)

    def evaluate(state: ScenarioState) -> float:
        if not isinstance(state, ScenarioState):
            raise TypeError("state must be an instance of ScenarioState")

        target_persona = persona if persona is not None else state.persona
        traj_result = simulate_trajectory(target_persona, state.steps, weights=(wt, wf, wl))
        final_state = traj_result.final_state

        base_risk = (
            wt * (1.0 - final_state.trust_level)
            + wf * final_state.physical_friction
            + wl * final_state.cognitive_load
        )
        base_risk = _clamp(base_risk)

        # Only the search state can confirm terminality. Simulator threshold breaches
        # remain risk signals for an incomplete prefix until the generator commits a
        # domain TerminalOutcome.
        is_terminal = state.terminal_outcome is not None

        if is_terminal:
            # Confirmed terminal states yield high risk in [0.85, 1.0]
            risk = 0.85 + 0.15 * base_risk
            return float(_clamp(risk, 0.85, 1.0))

        # Incomplete depth cutoffs or minor friction paths yield proportional lower risk in [0.1, 0.6]
        if not state.steps:
            return 0.0

        risk = 0.10 + 0.50 * base_risk
        return float(_clamp(risk, 0.10, 0.60))

    return evaluate


class PersonaSimulator:
    """Dynamic persona behavioral simulation engine."""

    def __init__(
        self,
        persona: Persona,
        *,
        weights: tuple[float, float, float] = (0.5, 0.3, 0.2),
    ) -> None:
        if not isinstance(persona, Persona):
            raise TypeError("persona must be an instance of Persona")
        self._persona = persona
        self._weights = _validate_and_normalize_weights(weights)

    @property
    def persona(self) -> Persona:
        return self._persona

    @property
    def weights(self) -> tuple[float, float, float]:
        return self._weights

    def initial_state(self) -> UserBehavioralState:
        return UserBehavioralState.from_persona(self.persona)

    def simulate_step(
        self,
        prior_state: UserBehavioralState,
        step: FailureStep,
        *,
        base_complexity: float | None = None,
        step_physical_effort: float | None = None,
        severity_weight: float | None = None,
        is_mitigation: bool | None = None,
        recovery_amount: float = 0.20,
    ) -> StepSimulationResult:
        return simulate_step(
            prior_state,
            step,
            self.persona,
            base_complexity=base_complexity,
            step_physical_effort=step_physical_effort,
            severity_weight=severity_weight,
            is_mitigation=is_mitigation,
            recovery_amount=recovery_amount,
        )

    def simulate_trajectory(
        self,
        steps: Sequence[FailureStep],
        *,
        initial_state: UserBehavioralState | None = None,
    ) -> TrajectorySimulationResult:
        return simulate_trajectory(
            self.persona,
            steps,
            initial_state=initial_state,
            weights=self.weights,
        )

    def create_evaluator(self) -> Callable[[ScenarioState], float]:
        return create_trajectory_evaluator(self.persona, weights=self.weights)
