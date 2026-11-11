"""Unit tests for the dynamic persona behavioral simulator (TASK-3.2)."""

from __future__ import annotations

import math
import random

import pytest
from pydantic import ValidationError

from prism.contracts.assumption import Assumption, AssumptionCategory, AssumptionPriority
from prism.contracts.product import Persona
from prism.contracts.scenario import FailureStep, TerminalOutcome
from prism.explorer.tree import LATSSearch, ScenarioState
from prism.simulator.user import (
    MAX_CONSECUTIVE_FAILURES,
    BehavioralAction,
    PersonaSimulator,
    StepSimulationResult,
    TrajectorySimulationResult,
    UserBehavioralState,
    create_trajectory_evaluator,
    simulate_step,
    simulate_trajectory,
)


@pytest.fixture
def student_persona() -> Persona:
    return Persona(
        id="persona_student",
        name="College Student",
        role_or_context="Undergraduate living in an 8-story dorm",
        friction_tolerance=0.35,
        behavioral_tendencies=("Values immediacy", "Carries heavy laundry basket"),
    )


@pytest.fixture
def baseline_step() -> FailureStep:
    return FailureStep(
        step_number=1,
        event_description="App indicates Machine 3 is free; student walks down stairs.",
        actor="Student",
        direct_consequence="Student expends physical effort based on app data.",
        emotional_or_friction_impact="High positive expectation.",
    )


@pytest.fixture
def second_step() -> FailureStep:
    return FailureStep(
        step_number=2,
        event_description="Student arrives to find Machine 3 actively spinning.",
        actor="Student",
        direct_consequence="Cannot do laundry, wasted physical trip.",
        emotional_or_friction_impact="Severe frustration and loss of trust.",
    )


@pytest.fixture
def sample_assumption() -> Assumption:
    return Assumption(
        id="asm_live_status",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust that a machine shown as available is truly empty",
        criticality=AssumptionPriority.CRITICAL,
    )


# ---------------------------------------------------------------------------
# 1. from_persona state initialization and baseline values
# ---------------------------------------------------------------------------


def test_from_persona_initialization(student_persona: Persona):
    state = UserBehavioralState.from_persona(student_persona)
    assert state.trust_level == 1.0
    assert state.cognitive_load == 0.0
    assert state.physical_friction == 0.0
    assert state.consecutive_failures == 0
    assert state.active_outcome == BehavioralAction.CONTINUE


def test_from_persona_rejects_non_persona():
    with pytest.raises(TypeError, match="persona must be an instance of Persona"):
        UserBehavioralState.from_persona("not a persona")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 2. Single-step failure friction increase and trust decay (exact math)
# ---------------------------------------------------------------------------


def test_single_step_failure_exact_math(student_persona: Persona, baseline_step: FailureStep):
    prior_state = UserBehavioralState.from_persona(student_persona)

    base_complexity = 0.12
    step_physical_effort = 0.14
    severity_weight = 1.10

    result = simulate_step(
        prior_state,
        baseline_step,
        student_persona,
        base_complexity=base_complexity,
        step_physical_effort=step_physical_effort,
        severity_weight=severity_weight,
    )

    # 1. Cognitive Load: delta_L = base_complexity * (1.0 + 0.25 * consecutive_failures)
    expected_delta_l = base_complexity * (1.0 + 0.25 * 0)
    assert result.delta_cognitive_load == pytest.approx(expected_delta_l)
    assert result.next_state.cognitive_load == pytest.approx(expected_delta_l)

    # 2. Physical Friction: delta_F = step_physical_effort / max(0.1, friction_tolerance)
    expected_delta_f = step_physical_effort / student_persona.friction_tolerance
    assert result.delta_physical_friction == pytest.approx(expected_delta_f)
    assert result.next_state.physical_friction == pytest.approx(expected_delta_f)

    # 3. Trust Decay: delta_T = -(severity_weight * delta_F + 0.5 * delta_L) * (1.2 ** consecutive_failures)
    expected_delta_t = -(severity_weight * expected_delta_f + 0.5 * expected_delta_l) * (1.2**0)
    assert result.delta_trust == pytest.approx(expected_delta_t)
    assert result.next_state.trust_level == pytest.approx(1.0 + expected_delta_t)

    assert result.next_state.consecutive_failures == 1
    assert result.step == baseline_step
    assert result.prior_state == prior_state
    assert len(result.explanation) > 0


# ---------------------------------------------------------------------------
# 3. Sensitivity to persona.friction_tolerance (lower tolerance = steeper friction)
# ---------------------------------------------------------------------------


def test_sensitivity_to_friction_tolerance(baseline_step: FailureStep):
    low_tol_persona = Persona(
        id="p_low",
        name="Low Tolerance",
        role_or_context="Zero patience",
        friction_tolerance=0.20,
    )
    high_tol_persona = Persona(
        id="p_high",
        name="High Tolerance",
        role_or_context="High patience",
        friction_tolerance=0.80,
    )

    state_low = UserBehavioralState.from_persona(low_tol_persona)
    state_high = UserBehavioralState.from_persona(high_tol_persona)

    res_low = simulate_step(
        state_low, baseline_step, low_tol_persona, step_physical_effort=0.20, base_complexity=0.10
    )
    res_high = simulate_step(
        state_high,
        baseline_step,
        high_tol_persona,
        step_physical_effort=0.20,
        base_complexity=0.10,
    )

    # Low tolerance (0.20) gives delta_F = 0.20 / 0.20 = 1.0
    # High tolerance (0.80) gives delta_F = 0.20 / 0.80 = 0.25
    assert res_low.delta_physical_friction == pytest.approx(1.0)
    assert res_high.delta_physical_friction == pytest.approx(0.25)
    assert res_low.delta_physical_friction > res_high.delta_physical_friction

    # Trust decay must be significantly steeper for low tolerance
    assert abs(res_low.delta_trust) > abs(res_high.delta_trust)
    assert res_low.next_state.trust_level < res_high.next_state.trust_level


def test_friction_tolerance_boundary_zero_handling(baseline_step: FailureStep):
    zero_tol_persona = Persona(
        id="p_zero",
        name="Zero Tolerance",
        role_or_context="Absolute zero tolerance",
        friction_tolerance=0.0,
    )
    state = UserBehavioralState.from_persona(zero_tol_persona)
    # denominator should be clamped to max(0.1, 0.0) = 0.1
    res = simulate_step(state, baseline_step, zero_tol_persona, step_physical_effort=0.15)
    assert res.delta_physical_friction == pytest.approx(0.15 / 0.10)


# ---------------------------------------------------------------------------
# 4. Nonlinear compounding of trust decay across consecutive failures
# ---------------------------------------------------------------------------


def test_nonlinear_compounding_across_consecutive_failures(
    student_persona: Persona, baseline_step: FailureStep
):
    # Step 1: consecutive_failures = 0
    state0 = UserBehavioralState.from_persona(student_persona)
    res1 = simulate_step(
        state0, baseline_step, student_persona, base_complexity=0.08, step_physical_effort=0.05
    )

    # Step 2: consecutive_failures = 1
    step2 = baseline_step.model_copy(update={"step_number": 2})
    res2 = simulate_step(
        res1.next_state,
        step2,
        student_persona,
        base_complexity=0.08,
        step_physical_effort=0.05,
    )

    # Step 3: consecutive_failures = 2
    step3 = baseline_step.model_copy(update={"step_number": 3})
    res3 = simulate_step(
        res2.next_state,
        step3,
        student_persona,
        base_complexity=0.08,
        step_physical_effort=0.05,
    )

    # The decay factor multiplies by 1.2 at each step, and delta_L multiplies by (1 + 0.25 * C)
    assert abs(res2.delta_trust) > abs(res1.delta_trust)
    assert abs(res3.delta_trust) > abs(res2.delta_trust)

    # Verify mathematical ratio between compounding factors
    # delta_F is identical across all 3 steps: 0.05 / 0.35
    delta_f = 0.05 / 0.35
    l1 = 0.08 * 1.0
    l2 = 0.08 * 1.25
    l3 = 0.08 * 1.50

    expected_decay1 = (1.0 * delta_f + 0.5 * l1) * 1.0
    expected_decay2 = (1.0 * delta_f + 0.5 * l2) * 1.2
    expected_decay3 = (1.0 * delta_f + 0.5 * l3) * (1.2**2)

    assert abs(res1.delta_trust) == pytest.approx(expected_decay1)
    assert abs(res2.delta_trust) == pytest.approx(expected_decay2)
    assert abs(res3.delta_trust) == pytest.approx(expected_decay3)


# ---------------------------------------------------------------------------
# 5. Absolute prevention of unjustified trust recovery during failure steps
# ---------------------------------------------------------------------------


def test_absolute_prevention_of_unjustified_trust_recovery(
    student_persona: Persona, baseline_step: FailureStep
):
    degraded_state = UserBehavioralState(
        cognitive_load=0.5,
        physical_friction=0.5,
        trust_level=0.4,
        consecutive_failures=2,
        active_outcome=BehavioralAction.SWITCH_CHANNEL,
    )

    # Standard failure step: trust MUST NOT increase
    res = simulate_step(degraded_state, baseline_step, student_persona)
    assert res.next_state.trust_level <= degraded_state.trust_level
    assert res.delta_trust <= 0.0

    # Even with zero complexity and zero effort, trust cannot increase
    res_zero = simulate_step(
        degraded_state,
        baseline_step,
        student_persona,
        base_complexity=0.0,
        step_physical_effort=0.0,
    )
    assert res_zero.next_state.trust_level <= degraded_state.trust_level
    assert res_zero.delta_trust <= 0.0


def test_justified_trust_recovery_on_mitigation(
    student_persona: Persona, baseline_step: FailureStep
):
    degraded_state = UserBehavioralState(
        cognitive_load=0.6,
        physical_friction=0.5,
        trust_level=0.3,
        consecutive_failures=3,
        active_outcome=BehavioralAction.ABANDON,
    )

    recovery_step = FailureStep(
        step_number=4,
        event_description="Support agent issues apology provided and instant refund provided.",
        actor="Support Agent",
        direct_consequence="Student receives laundry card credit; problem resolved.",
        emotional_or_friction_impact="Appreciation for swift compensation granted.",
    )

    # Recovery language alone is not verified and must not authorize recovery.
    unverified = simulate_step(degraded_state, recovery_step, student_persona)
    assert unverified.delta_trust <= 0.0
    assert unverified.next_state.consecutive_failures == 4

    # Explicit verified mitigation authorizes recovery.
    res_explicit = simulate_step(
        degraded_state,
        baseline_step,
        student_persona,
        is_mitigation=True,
        recovery_amount=0.25,
    )
    assert res_explicit.delta_trust == pytest.approx(0.25)
    assert res_explicit.next_state.trust_level == pytest.approx(0.55)
    assert res_explicit.next_state.consecutive_failures == 0


def test_negated_mitigation_language_cannot_recover_trust(student_persona: Persona):
    degraded_state = UserBehavioralState(
        cognitive_load=0.5,
        physical_friction=0.5,
        trust_level=0.4,
        consecutive_failures=2,
    )
    negated_step = FailureStep(
        step_number=1,
        event_description="Refund provided was promised but never delivered.",
        actor="Support Agent",
        direct_consequence="Issue unresolved and user receives nothing.",
        emotional_or_friction_impact="Harm worsened despite the promise.",
    )

    result = simulate_step(degraded_state, negated_step, student_persona)

    assert result.delta_trust <= 0.0
    assert result.next_state.trust_level <= degraded_state.trust_level
    assert result.next_state.consecutive_failures == 3


def test_non_boolean_mitigation_flag_is_rejected(
    student_persona: Persona, baseline_step: FailureStep
):
    with pytest.raises(TypeError, match="is_mitigation must be a boolean or None"):
        simulate_step(
            UserBehavioralState(),
            baseline_step,
            student_persona,
            is_mitigation="false",  # type: ignore[arg-type]
        )


def test_trust_recovery_capped_at_one(student_persona: Persona, baseline_step: FailureStep):
    near_full_state = UserBehavioralState(
        cognitive_load=0.1,
        physical_friction=0.1,
        trust_level=0.95,
        consecutive_failures=0,
        active_outcome=BehavioralAction.CONTINUE,
    )
    res = simulate_step(
        near_full_state,
        baseline_step,
        student_persona,
        is_mitigation=True,
        recovery_amount=0.30,
    )
    assert res.next_state.trust_level == 1.0
    assert res.delta_trust == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# 6. Behavioral outcome escalation (CONTINUE -> SWITCH_CHANNEL -> ESCALATE)
# ---------------------------------------------------------------------------


def test_behavioral_outcome_escalation_path(student_persona: Persona):
    # Step 1: Student is in dorm room (baseline: CONTINUE)
    initial_state = UserBehavioralState.from_persona(student_persona)
    assert initial_state.active_outcome == BehavioralAction.CONTINUE

    # Step 1: Wasted trip, walking stairs with laundry basket
    step1 = FailureStep(
        step_number=1,
        event_description="App indicates Machine 3 is free; student walks down stairs carrying basket.",
        actor="Student",
        direct_consequence="Student expends physical effort walking down.",
        emotional_or_friction_impact="Wasted trip and high friction.",
    )
    res1 = simulate_step(
        initial_state,
        step1,
        student_persona,
        step_physical_effort=0.18,
        base_complexity=0.10,
    )
    # Friction (0.18 / 0.35 = 0.514) exceeds tolerance while trust remains above
    # the abandonment threshold -> SWITCH_CHANNEL.
    assert res1.action == BehavioralAction.SWITCH_CHANNEL
    assert res1.next_state.active_outcome == BehavioralAction.SWITCH_CHANNEL

    # Step 2: Machine in basement is occupied; wasted trip; compounding failure causes trust collapse
    step2 = FailureStep(
        step_number=2,
        event_description="Student arrives to find Machine 3 actively running; laundry cannot be done.",
        actor="Student",
        direct_consequence="Wasted manual trip; cannot clean clothes.",
        emotional_or_friction_impact="Severe frustration, anger, and trust collapse.",
    )
    res2 = simulate_step(
        res1.next_state,
        step2,
        student_persona,
        step_physical_effort=0.25,
        base_complexity=0.15,
    )
    # Compounding trust decay drops trust <= 0.20 -> ESCALATE and TRUST_EROSION
    assert res2.action == BehavioralAction.ESCALATE
    assert res2.next_state.active_outcome == BehavioralAction.ESCALATE
    assert res2.breached_outcome == TerminalOutcome.TRUST_EROSION


def test_other_behavioral_actions(student_persona: Persona, baseline_step: FailureStep):
    # RETRY: minor cognitive load with healthy trust
    mild_state = UserBehavioralState(
        cognitive_load=0.25,
        physical_friction=0.10,
        trust_level=0.75,
        consecutive_failures=1,
        active_outcome=BehavioralAction.RETRY,
    )
    assert mild_state.active_outcome == BehavioralAction.RETRY

    # SEEK_HELP: high cognitive load / confusion, low physical friction
    confused_state = UserBehavioralState(
        cognitive_load=0.65,
        physical_friction=0.15,
        trust_level=0.55,
        consecutive_failures=1,
        active_outcome=BehavioralAction.CONTINUE,
    )
    step_confusing = FailureStep(
        step_number=1,
        event_description="App shows cryptic error message.",
        actor="User",
        direct_consequence="User is confused.",
        emotional_or_friction_impact="High ambiguity.",
    )
    res_help = simulate_step(
        confused_state,
        step_confusing,
        student_persona,
        base_complexity=0.0,
        step_physical_effort=0.0,
    )
    assert res_help.action == BehavioralAction.SEEK_HELP

    # ABANDON: trust drops into abandonment range or 3 consecutive failures.
    # Exercise the transition instead of trusting a manually supplied label.
    churning_state = UserBehavioralState(
        cognitive_load=0.1,
        physical_friction=0.9,
        trust_level=0.30,
        consecutive_failures=2,
    )
    churn_result = simulate_step(
        churning_state,
        baseline_step,
        student_persona,
        base_complexity=0.0,
        step_physical_effort=0.0,
        severity_weight=0.0,
    )
    assert churn_result.action == BehavioralAction.ABANDON
    assert churn_result.breached_outcome == TerminalOutcome.USER_CHURN_OR_DISUSE


# ---------------------------------------------------------------------------
# 7. Bounded clamping ([0.0, 1.0] invariants on load, friction, trust)
# ---------------------------------------------------------------------------


def test_clamping_under_extreme_inputs(student_persona: Persona, baseline_step: FailureStep):
    state = UserBehavioralState.from_persona(student_persona)

    # Massive physical effort and complexity
    res = simulate_step(
        state,
        baseline_step,
        student_persona,
        step_physical_effort=100.0,
        base_complexity=100.0,
        severity_weight=10.0,
    )
    assert res.next_state.physical_friction == 1.0
    assert res.next_state.cognitive_load == 1.0
    assert res.next_state.trust_level == 0.0

    # Negative bounds test on Pydantic contract
    with pytest.raises(ValidationError):
        UserBehavioralState(trust_level=-0.1)

    with pytest.raises(ValidationError):
        UserBehavioralState(trust_level=1.1)

    with pytest.raises(ValidationError):
        UserBehavioralState(cognitive_load=1.5)

    with pytest.raises(ValidationError):
        UserBehavioralState(physical_friction=-0.2)

    with pytest.raises(ValidationError):
        UserBehavioralState(consecutive_failures=-1)


# ---------------------------------------------------------------------------
# 8. Trajectory simulation over multi-step failure chains
# ---------------------------------------------------------------------------


def test_trajectory_simulation_folds_correctly(
    student_persona: Persona, baseline_step: FailureStep, second_step: FailureStep
):
    step3 = FailureStep(
        step_number=3,
        event_description="Student uninstalls app and posts angry dorm Slack review.",
        actor="Student",
        direct_consequence="Student churns completely.",
        emotional_or_friction_impact="Total betrayal of expectations.",
    )

    steps = [baseline_step, second_step, step3]
    result = simulate_trajectory(student_persona, steps)

    # The second step breaches trust erosion, so the terminal trajectory must not
    # process the third step.
    assert len(result.step_results) == 2
    assert result.initial_state.trust_level == 1.0
    assert result.step_results[0].next_state == result.step_results[1].prior_state
    assert result.final_state == result.step_results[1].next_state

    # Check terminal outcome detection
    assert result.terminal_outcome == TerminalOutcome.TRUST_EROSION
    assert result.is_terminal is True
    assert result.final_action == BehavioralAction.ESCALATE
    assert len(result.explanations) == 2
    assert 0.0 <= result.risk_score <= 1.0


def test_trajectory_simulation_empty_steps(student_persona: Persona):
    result = simulate_trajectory(student_persona, [])
    assert len(result.step_results) == 0
    assert result.initial_state.trust_level == 1.0
    assert result.final_state.trust_level == 1.0
    assert result.terminal_outcome is None
    assert result.is_terminal is False
    assert result.risk_score == 0.0


def test_trajectory_stops_at_first_terminal_breach(student_persona: Persona):
    terminal_step = FailureStep(
        step_number=1,
        event_description="Critical dangerous physical collapse.",
        actor="Student",
        direct_consequence="Manual heavy walk causes severe harm.",
        emotional_or_friction_impact="Complete loss and trust erosion.",
    )
    recovery_after_terminal = FailureStep(
        step_number=2,
        event_description="Issue resolved.",
        actor="Support Agent",
        direct_consequence="Refund issued.",
        emotional_or_friction_impact="Apology accepted.",
    )

    result = simulate_trajectory(student_persona, [terminal_step, recovery_after_terminal])

    assert result.terminal_outcome == TerminalOutcome.TRUST_EROSION
    assert len(result.step_results) == 1
    assert result.final_action == BehavioralAction.ESCALATE
    assert result.final_state.trust_level <= 0.20


# ---------------------------------------------------------------------------
# 9. Evaluator adapter integration with ScenarioState and LATSSearch
# ---------------------------------------------------------------------------


def test_evaluator_adapter_risk_scoring(
    student_persona: Persona,
    sample_assumption: Assumption,
    baseline_step: FailureStep,
    second_step: FailureStep,
):
    evaluator = create_trajectory_evaluator(student_persona)

    # 1. Empty state
    empty_state = ScenarioState(
        assumption=sample_assumption,
        persona=student_persona,
        steps=(),
    )
    assert evaluator(empty_state) == 0.0

    # 2. Incomplete prefix path: must be in [0.10, 0.60]
    prefix_state = ScenarioState(
        assumption=sample_assumption,
        persona=student_persona,
        steps=(baseline_step,),
    )
    score_prefix = evaluator(prefix_state)
    assert 0.10 <= score_prefix <= 0.60

    # 3. Confirmed terminal state: must be in [0.85, 1.0]
    terminal_state = ScenarioState(
        assumption=sample_assumption,
        persona=student_persona,
        steps=(baseline_step, second_step),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    score_terminal = evaluator(terminal_state)
    assert 0.85 <= score_terminal <= 1.0
    assert score_terminal > score_prefix


def test_evaluator_keeps_unconfirmed_threshold_breach_in_incomplete_band(
    student_persona: Persona, sample_assumption: Assumption
):
    severe_step = FailureStep(
        step_number=1,
        event_description="Critical dangerous physical collapse.",
        actor="Student",
        direct_consequence="Manual heavy walk causes severe harm.",
        emotional_or_friction_impact="Complete loss and trust erosion.",
    )
    incomplete_state = ScenarioState(
        assumption=sample_assumption,
        persona=student_persona,
        steps=(severe_step,),
    )

    score = create_trajectory_evaluator()(incomplete_state)

    assert incomplete_state.terminal_outcome is None
    assert 0.10 <= score <= 0.60


def test_evaluator_adapter_plugs_into_lats_search(
    student_persona: Persona,
    sample_assumption: Assumption,
    baseline_step: FailureStep,
    second_step: FailureStep,
):
    evaluator = create_trajectory_evaluator(student_persona)

    initial_state = ScenarioState(
        assumption=sample_assumption,
        persona=student_persona,
        steps=(),
    )

    def mock_generator(state: ScenarioState):
        if len(state.steps) == 0:
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(baseline_step,),
            )
        elif len(state.steps) == 1:
            # Yield two branching extensions: one minor friction, one terminal
            step2_mild = FailureStep(
                step_number=2,
                event_description="Student waits 5 minutes and machine opens.",
                actor="Student",
                direct_consequence="Delayed but successful.",
                emotional_or_friction_impact="Minor delay.",
            )
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(baseline_step, step2_mild),
            )
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(baseline_step, second_step),
                terminal_outcome=TerminalOutcome.TRUST_EROSION,
            )

    search = LATSSearch(
        generate=mock_generator,
        evaluate=evaluator,
        max_iterations=15,
        max_depth=3,
        rng=random.Random(42),
    )

    best_node = search.search(initial_state)
    assert best_node is not None
    assert best_node.visits > 0
    # The search should identify the severe terminal failure as higher mean risk
    assert best_node.mean_value >= 0.85
    assert best_node.is_terminal is True


# ---------------------------------------------------------------------------
# 10. Strict immutability: Contracts and inputs are never mutated
# ---------------------------------------------------------------------------


def test_strict_immutability(
    student_persona: Persona, baseline_step: FailureStep, second_step: FailureStep
):
    orig_tolerance = student_persona.friction_tolerance
    orig_actor = baseline_step.actor

    state = UserBehavioralState.from_persona(student_persona)
    result = simulate_step(state, baseline_step, student_persona)
    traj_result = simulate_trajectory(student_persona, [baseline_step, second_step])

    # Inputs unchanged
    assert student_persona.friction_tolerance == orig_tolerance
    assert baseline_step.actor == orig_actor

    # Persona and FailureStep immutability
    with pytest.raises(ValidationError):
        student_persona.friction_tolerance = 0.99  # type: ignore[misc]

    with pytest.raises(ValidationError):
        baseline_step.actor = "Hacker"  # type: ignore[misc]

    # Simulator states immutability
    with pytest.raises(ValidationError):
        state.trust_level = 0.5  # type: ignore[misc]

    with pytest.raises(ValidationError):
        result.delta_trust = 0.0  # type: ignore[misc]

    with pytest.raises(ValidationError):
        traj_result.risk_score = 0.5  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 11. PersonaSimulator object-oriented interface
# ---------------------------------------------------------------------------


def test_persona_simulator_instance_methods(student_persona: Persona, baseline_step: FailureStep):
    sim = PersonaSimulator(student_persona)
    assert sim.persona == student_persona
    assert sim.weights == (0.5, 0.3, 0.2)

    init_state = sim.initial_state()
    assert init_state.trust_level == 1.0

    step_res = sim.simulate_step(init_state, baseline_step)
    assert isinstance(step_res, StepSimulationResult)

    traj_res = sim.simulate_trajectory([baseline_step])
    assert isinstance(traj_res, TrajectorySimulationResult)

    evaluator = sim.create_evaluator()
    assert callable(evaluator)


# ---------------------------------------------------------------------------
# 12. Input validation and error handling
# ---------------------------------------------------------------------------


def test_input_validation_and_errors(student_persona: Persona, baseline_step: FailureStep):
    state = UserBehavioralState.from_persona(student_persona)

    # Invalid prior_state
    with pytest.raises(TypeError, match="prior_state must be a UserBehavioralState"):
        simulate_step("invalid", baseline_step, student_persona)  # type: ignore[arg-type]

    # Invalid step
    with pytest.raises(TypeError, match="step must be a FailureStep"):
        simulate_step(state, "invalid", student_persona)  # type: ignore[arg-type]

    # Invalid persona
    with pytest.raises(TypeError, match="persona must be a Persona"):
        simulate_step(state, baseline_step, "invalid")  # type: ignore[arg-type]

    # Negative complexity
    with pytest.raises(ValueError, match="base_complexity must be a finite non-negative number"):
        simulate_step(state, baseline_step, student_persona, base_complexity=-0.1)

    # Non-finite effort
    with pytest.raises(
        ValueError, match="step_physical_effort must be a finite non-negative number"
    ):
        simulate_step(state, baseline_step, student_persona, step_physical_effort=math.nan)

    # Invalid weights in evaluator
    with pytest.raises(TypeError, match="weights must be a tuple of 3 numbers"):
        create_trajectory_evaluator(student_persona, weights=(0.5, 0.5))  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="weights must be finite non-negative numbers"):
        create_trajectory_evaluator(student_persona, weights=(-0.5, 0.3, 0.2))

    with pytest.raises(ValueError, match="sum of weights must be finite and positive"):
        create_trajectory_evaluator(student_persona, weights=(0.0, 0.0, 0.0))

    with pytest.raises(ValueError, match="sum of weights must be finite and positive"):
        create_trajectory_evaluator(student_persona, weights=(1e308, 1e308, 1e308))


def test_extreme_failure_counter_is_bounded_and_finite(
    student_persona: Persona, baseline_step: FailureStep
):
    state = UserBehavioralState(consecutive_failures=MAX_CONSECUTIVE_FAILURES)
    result = simulate_step(
        state,
        baseline_step,
        student_persona,
        base_complexity=0.1,
        step_physical_effort=0.1,
        severity_weight=1.0,
    )

    assert result.next_state.consecutive_failures == MAX_CONSECUTIVE_FAILURES
    assert math.isfinite(result.delta_cognitive_load)
    assert math.isfinite(result.delta_physical_friction)
    assert math.isfinite(result.delta_trust)

    with pytest.raises(ValidationError):
        UserBehavioralState(consecutive_failures=MAX_CONSECUTIVE_FAILURES + 1)


@pytest.mark.parametrize(
    "field", ["delta_cognitive_load", "delta_physical_friction", "delta_trust"]
)
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_step_result_rejects_nonfinite_deltas(
    field: str,
    value: float,
    baseline_step: FailureStep,
):
    state = UserBehavioralState()
    payload = {
        "prior_state": state,
        "next_state": state,
        "step": baseline_step,
        "delta_cognitive_load": 0.0,
        "delta_physical_friction": 0.0,
        "delta_trust": 0.0,
        "action": BehavioralAction.CONTINUE,
        "explanation": "Finite transition.",
    }
    payload[field] = value

    with pytest.raises(ValidationError):
        StepSimulationResult(**payload)
