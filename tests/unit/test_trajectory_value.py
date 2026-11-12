"""Comprehensive unit and adversarial tests for TASK-3.3 Trajectory Evaluator & Value Function."""

from __future__ import annotations

import math
import os
import random
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.base import PrismContract
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingAssessment,
    GroundingLevel,
)
from prism.contracts.product import Persona
from prism.contracts.scenario import (
    FailureStep,
    FailureTrajectory,
    ScenarioTree,
    TerminalOutcome,
)
from prism.explorer import (
    DEFAULT_POLICY_VERSION,
    BehavioralActionRiskConfig,
    CriticalityWeightConfig,
    EvidenceEvaluation,
    EvidenceSupportStatus,
    LATSSearch,
    ScenarioState,
    ScenarioTreeEvaluation,
    SearchNode,
    TerminalOutcomeSeverityConfig,
    TrajectoryEvaluation,
    TrajectoryEvaluator,
    TrajectoryEvaluatorConfig,
    TrajectoryScoreBreakdown,
    ValidationStatusPriorConfig,
    build_trajectory_id,
    build_trajectory_title,
    collect_search_endpoints,
    compute_branch_diversity,
    compute_pairwise_diversity,
)
from prism.memory.evidence_store import EvidenceStore
from prism.simulator import BehavioralAction, PersonaSimulator, create_trajectory_evaluator

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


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
def tolerant_persona() -> Persona:
    return Persona(
        id="persona_patient",
        name="Patient Resident",
        role_or_context="Flexible schedule resident",
        friction_tolerance=0.90,
    )


@pytest.fixture
def vulnerable_assumption() -> Assumption:
    return Assumption(
        id="asm_live_status",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust that a machine shown as vacant is physically empty.",
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.VULNERABLE,
        confidence_score=0.90,
    )


@pytest.fixture
def uninvestigated_assumption() -> Assumption:
    return Assumption(
        id="asm_uninvestigated",
        product_id="prod_laundry",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Users verify app status before carrying clothes.",
        criticality=AssumptionPriority.MEDIUM,
        status=ValidationStatus.UNINVESTIGATED,
    )


@pytest.fixture
def grounded_assumption() -> Assumption:
    return Assumption(
        id="asm_grounded",
        product_id="prod_laundry",
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Power supply remains uninterrupted in normal operation.",
        criticality=AssumptionPriority.LOW,
        status=ValidationStatus.GROUNDED,
        confidence_score=0.92,
    )


@pytest.fixture
def laundry_steps() -> tuple[FailureStep, FailureStep]:
    step1 = FailureStep(
        step_number=1,
        event_description="App indicates Machine 3 is free; student walks down stairs.",
        actor="Student",
        direct_consequence="Student expends physical effort based on app data.",
        emotional_or_friction_impact="Expects an empty washer downstairs.",
    )
    step2 = FailureStep(
        step_number=2,
        event_description="Student arrives to find Machine 3 actively spinning.",
        actor="Student",
        direct_consequence="Cannot do laundry; wasted physical trip.",
        emotional_or_friction_impact="Severe frustration and loss of trust.",
    )
    return step1, step2


@pytest.fixture
def mild_step() -> FailureStep:
    return FailureStep(
        step_number=1,
        event_description="Notification badge takes two seconds to refresh.",
        actor="User",
        direct_consequence="Brief visual hesitation.",
        emotional_or_friction_impact="Negligible pause.",
    )


@pytest.fixture
def independent_vuln_evidence() -> list[EvidenceItem]:
    now = datetime.now(UTC)
    return [
        EvidenceItem(
            id="ev_app_1",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="https://apps.apple.com/us/app/dorm-laundry/id123",
            title_or_context="App Store Reviews",
            content="App said washer was free, walked downstairs with basket and it was running.",
            relevance_score=0.94,
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            harvested_at=now,
        ),
        EvidenceItem(
            id="ev_reddit_2",
            source_type=EvidenceSourceType.FORUM_COMMUNITY,
            source_reference="https://reddit.com/r/college/comments/abc/laundry",
            title_or_context="College Forum",
            content="Basement Wi-Fi drops constantly so vacant indicators go stale.",
            relevance_score=0.90,
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            harvested_at=now,
        ),
    ]


@pytest.fixture
def same_source_evidence() -> list[EvidenceItem]:
    now = datetime.now(UTC)
    base_url = "https://www.reddit.com/r/dorm/comments/xyz999/laundry_post"
    return [
        EvidenceItem(
            id="ev_dup_src_1",
            source_type=EvidenceSourceType.FORUM_COMMUNITY,
            source_reference=base_url,
            title_or_context="Reddit Thread",
            content="Excerpt 1: App showed machine open when full.",
            relevance_score=0.92,
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            harvested_at=now,
        ),
        EvidenceItem(
            id="ev_dup_src_2",
            source_type=EvidenceSourceType.FORUM_COMMUNITY,
            source_reference=f"{base_url}/#comment-42",
            title_or_context="Reddit Thread Comment",
            content="Excerpt 2: Same thread confirming wasted trips.",
            relevance_score=0.88,
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            harvested_at=now,
        ),
    ]


# ---------------------------------------------------------------------------
# 1 & 2. Contract inheritance, immutability, and extra="forbid"
# ---------------------------------------------------------------------------


def test_all_config_and_result_models_inherit_prism_contract_and_forbid_extras(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    config_classes = (
        TerminalOutcomeSeverityConfig,
        CriticalityWeightConfig,
        ValidationStatusPriorConfig,
        BehavioralActionRiskConfig,
        TrajectoryEvaluatorConfig,
    )
    for cls in config_classes:
        assert issubclass(cls, PrismContract)
        instance = cls()
        with pytest.raises(ValidationError):
            cls(unexpected_extra_field="forbidden")  # type: ignore[call-arg]
        first_field = next(iter(cls.model_fields))
        with pytest.raises(ValidationError):
            setattr(instance, first_field, getattr(instance, first_field))

    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)
    terminal_state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )
    evaluation = evaluator.evaluate(terminal_state)
    tree_eval = evaluator.build_scenario_tree(
        "prod_laundry", [terminal_state], total_branches_explored=4
    )

    for result_obj in (
        evaluation,
        evaluation.breakdown,
        evaluation.evidence,
        tree_eval,
    ):
        assert isinstance(result_obj, PrismContract)
    assert isinstance(evaluation, TrajectoryEvaluation)

    with pytest.raises(ValidationError):
        evaluation.explanation = "mutated"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        evaluation.breakdown.final_score = 0.0  # type: ignore[misc]
    with pytest.raises(ValidationError):
        evaluation.evidence.score = 0.0  # type: ignore[misc]
    with pytest.raises(ValidationError):
        tree_eval.overall_diversity_score = 0.5  # type: ignore[misc]

    with pytest.raises(ValidationError):
        EvidenceEvaluation(notes="ok", extra_field=1)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        TrajectoryScoreBreakdown(
            likelihood_score=0.5,
            severity_score=0.5,
            behavioral_risk_score=0.5,
            evidence_score=0.5,
            local_score=0.5,
            final_score=0.5,
            simulator_risk_score=0.5,
            simulator_lats_score=0.5,
            policy_version=DEFAULT_POLICY_VERSION,
            extra_field=1,  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# 3 & 14. Valid terminal evaluation & expected positive case
# ---------------------------------------------------------------------------


def test_valid_terminal_trajectory_evaluation_positive_case(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    store = EvidenceStore(":memory:")
    store.add_items(independent_vuln_evidence)

    evaluator = TrajectoryEvaluator(evidence_store=store)
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )

    ev = evaluator.evaluate(state)

    assert ev.is_terminal is True
    assert ev.has_steps is True
    assert ev.policy_version == DEFAULT_POLICY_VERSION
    assert ev.breakdown.policy_version == DEFAULT_POLICY_VERSION
    assert ev.breakdown.branch_diversity_score is None
    assert ev.breakdown.local_score == ev.breakdown.final_score
    assert ev.evidence.status == EvidenceSupportStatus.VERIFIED
    assert ev.evidence.has_missing_evidence is False
    assert ev.evidence.independent_source_count == 2
    assert ev.evidence.grounding_level == GroundingLevel.STRONG_EVIDENCE
    assert ev.simulation.final_action == BehavioralAction.ESCALATE

    # Positive grounded severe case should score cleanly in high risk band.
    assert ev.likelihood_score >= 0.75
    assert ev.severity_score >= 0.75
    assert ev.behavioral_risk_score >= 0.80
    assert ev.evidence_score >= 0.65
    assert ev.score >= 0.75
    assert 0.0 <= ev.score <= 1.0
    assert "Terminal(TRUST_EROSION)" in ev.explanation
    assert DEFAULT_POLICY_VERSION in ev.explanation


# ---------------------------------------------------------------------------
# 4 & 5. Incomplete paths and empty-step states
# ---------------------------------------------------------------------------


def test_incomplete_paths_are_scored_but_cannot_become_failure_trajectory(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)
    incomplete_state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=None,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )

    ev = evaluator.evaluate(incomplete_state)
    assert ev.is_terminal is False
    assert 0.0 < ev.score <= evaluator.config.incomplete_score_cap
    assert "Incomplete" in ev.explanation

    with pytest.raises(ValueError, match="incomplete path"):
        evaluator.to_failure_trajectory(incomplete_state)
    with pytest.raises(ValueError, match="incomplete path"):
        evaluator.to_failure_trajectory(ev)


def test_empty_step_states_are_handled_honestly(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)

    empty_incomplete = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(),
        terminal_outcome=None,
        supporting_evidence_ids=(),
    )
    ev_empty = evaluator.evaluate(empty_incomplete)
    assert ev_empty.has_steps is False
    assert ev_empty.is_terminal is False
    assert ev_empty.likelihood_score == 0.0
    assert ev_empty.severity_score == 0.0
    assert ev_empty.behavioral_risk_score == 0.0
    assert ev_empty.evidence_score == 0.0
    assert ev_empty.score == 0.0
    assert ev_empty.evidence.has_missing_evidence is True
    assert ev_empty.evidence.status == EvidenceSupportStatus.MISSING

    # Even if an outcome flag is present without any causal steps, likelihood & behavioral risk stay 0.
    empty_terminal = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1",),
    )
    ev_empty_term = evaluator.evaluate(empty_terminal)
    assert ev_empty_term.has_steps is False
    assert ev_empty_term.behavioral_risk_score == 0.0
    assert ev_empty_term.likelihood_score == 0.0
    assert 0.0 <= ev_empty_term.score <= 1.0

    with pytest.raises(ValueError, match="empty-step"):
        evaluator.to_failure_trajectory(empty_terminal)


# ---------------------------------------------------------------------------
# 6 & 7. Missing evidence & duplicate evidence IDs / duplicate source fingerprints
# ---------------------------------------------------------------------------


def test_missing_and_unverified_evidence_remain_explicitly_visible(
    uninvestigated_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)

    no_evidence_state = ScenarioState(
        assumption=uninvestigated_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
        supporting_evidence_ids=(),
    )
    ev_missing = evaluator.evaluate(no_evidence_state)
    assert ev_missing.evidence.status == EvidenceSupportStatus.MISSING
    assert ev_missing.evidence.has_missing_evidence is True
    assert ev_missing.evidence.score == 0.0
    assert ev_missing.evidence_score == 0.0
    assert ev_missing.evidence.grounding_level == GroundingLevel.NO_EVIDENCE_FOUND
    assert "Missing empirical evidence" in ev_missing.explanation

    # Unverified IDs without lookup must NOT pretend to be verified or average-imputed.
    unverified_evaluator = TrajectoryEvaluator()
    cited_unverified_state = no_evidence_state.model_copy(
        update={"supporting_evidence_ids": ("fake_1", "fake_2", "fake_3")}
    )
    ev_unverified = unverified_evaluator.evaluate(cited_unverified_state)
    assert ev_unverified.evidence.status == EvidenceSupportStatus.UNVERIFIED
    assert ev_unverified.evidence.has_missing_evidence is True
    assert ev_unverified.evidence.score == 0.0
    assert ev_unverified.evidence.unresolved_evidence_ids == ("fake_1", "fake_2", "fake_3")

    # Partial resolution tracks missing IDs transparently.
    partial_state = no_evidence_state.model_copy(
        update={"supporting_evidence_ids": ("ev_app_1", "missing_id")}
    )
    ev_partial = evaluator.evaluate(partial_state)
    assert ev_partial.evidence.status == EvidenceSupportStatus.PARTIAL
    assert ev_partial.evidence.has_missing_evidence is True
    assert ev_partial.evidence.resolved_evidence_ids == ("ev_app_1",)
    assert ev_partial.evidence.unresolved_evidence_ids == ("missing_id",)


def test_duplicate_evidence_ids_and_same_source_excerpts_do_not_inflate_plausibility(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
    same_source_evidence: list[EvidenceItem],
):
    all_items = [*independent_vuln_evidence, *same_source_evidence]
    evaluator = TrajectoryEvaluator(evidence_items=all_items)

    single_id_state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1",),
    )
    duplicate_ids_state = single_id_state.model_copy(
        update={"supporting_evidence_ids": ("ev_app_1", "ev_app_1", "ev_app_1", "ev_app_1")}
    )
    same_source_two_ids = single_id_state.model_copy(
        update={"supporting_evidence_ids": ("ev_dup_src_1", "ev_dup_src_2")}
    )
    same_source_one_id = single_id_state.model_copy(
        update={"supporting_evidence_ids": ("ev_dup_src_1",)}
    )
    two_independent_state = single_id_state.model_copy(
        update={"supporting_evidence_ids": ("ev_app_1", "ev_reddit_2")}
    )

    ev_single = evaluator.evaluate(single_id_state)
    ev_dup = evaluator.evaluate(duplicate_ids_state)
    ev_same_two = evaluator.evaluate(same_source_two_ids)
    ev_same_one = evaluator.evaluate(same_source_one_id)
    ev_indep_two = evaluator.evaluate(two_independent_state)

    assert ev_dup.evidence_score == pytest.approx(ev_single.evidence_score)
    assert ev_dup.likelihood_score == pytest.approx(ev_single.likelihood_score)
    assert ev_dup.evidence.independent_source_count == 1
    assert ev_dup.evidence.raw_cited_count == 4

    # Two different IDs from the same canonical source fingerprint collapse to 1 source.
    assert ev_same_two.evidence.independent_source_count == 1
    assert ev_same_two.evidence_score == pytest.approx(ev_same_one.evidence_score)
    assert ev_indep_two.evidence.independent_source_count == 2
    assert ev_indep_two.evidence_score > ev_same_two.evidence_score
    assert ev_indep_two.likelihood_score > ev_same_two.likelihood_score


def test_explicit_grounding_and_injected_evidence_scorer_support(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=(),
    )
    assessment = GroundingAssessment(
        subject_id=vulnerable_assumption.id,
        evidence_items=tuple(independent_vuln_evidence),
        grounding_level=GroundingLevel.STRONG_EVIDENCE,
        critique_notes="Two independent sources confirm failure.",
    )
    ev_with_assessment = TrajectoryEvaluator().evaluate(state, grounding_assessment=assessment)
    assert ev_with_assessment.evidence.status == EvidenceSupportStatus.VERIFIED
    assert ev_with_assessment.evidence.independent_source_count == 2
    assert ev_with_assessment.evidence_score > 0.65

    injected = TrajectoryEvaluator(evidence_scorer=lambda s, ids: 0.42)
    state_with_id = state.model_copy(update={"supporting_evidence_ids": ("ev_1", "ev_1")})
    ev_injected = injected.evaluate(state_with_id)
    assert ev_injected.evidence_score == pytest.approx(0.42)
    assert ev_injected.evidence.cited_evidence_ids == ("ev_1",)


# ---------------------------------------------------------------------------
# 8 & 9. Exact data preservation and deterministic IDs/scoring
# ---------------------------------------------------------------------------


def test_failure_trajectory_preserves_inputs_and_uses_deterministic_ids(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)
    evidence_tuple = ("ev_app_1", "ev_app_1", "ev_reddit_2")
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=evidence_tuple,
    )

    traj1 = evaluator.to_failure_trajectory(state)
    traj2 = evaluator.to_failure_trajectory(state)

    assert isinstance(traj1, FailureTrajectory)
    assert traj1 == traj2
    assert traj1.id.startswith("traj_") and len(traj1.id) == 21
    assert traj1.trigger_assumption_id == vulnerable_assumption.id
    assert traj1.steps == laundry_steps
    assert traj1.terminal_outcome == TerminalOutcome.TRUST_EROSION
    # Evidence IDs preserved verbatim even though scoring deduplicated duplicates.
    assert traj1.supporting_evidence_ids == evidence_tuple
    assert traj1.title == build_trajectory_title(state)

    # Different steps produce collision-resistant distinct IDs.
    altered = state.model_copy(
        update={
            "steps": (
                laundry_steps[0],
                laundry_steps[1].model_copy(update={"direct_consequence": "Different effect."}),
            )
        }
    )
    assert build_trajectory_id(altered) != traj1.id


def test_trajectory_id_is_independent_of_python_hash_seed(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )
    expected_id = build_trajectory_id(state)
    expected_title = build_trajectory_title(state)
    state_json = state.model_dump_json()

    script = (
        "import sys; "
        "from prism.explorer import ScenarioState, build_trajectory_id, build_trajectory_title; "
        "s = ScenarioState.model_validate_json(sys.stdin.read()); "
        "print(build_trajectory_id(s) + '|' + build_trajectory_title(s))"
    )
    outputs = []
    for seed in ("1", "99991"):
        env = dict(os.environ, PYTHONHASHSEED=seed)
        proc = subprocess.run(
            [sys.executable, "-c", script],
            input=state_json,
            text=True,
            capture_output=True,
            env=env,
            check=True,
        )
        outputs.append(proc.stdout.strip())

    assert outputs == [f"{expected_id}|{expected_title}", f"{expected_id}|{expected_title}"]


# ---------------------------------------------------------------------------
# 10, 11 & 12. Numeric safety, bool/NaN/Inf rejection, and weight normalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_val", [True, False, math.nan, math.inf, -math.inf, "0.5", 10**1000])
def test_config_rejects_bool_nonfinite_and_invalid_numeric_inputs(bad_val):
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(likelihood_weight=bad_val)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(branch_diversity_weight=bad_val)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(incomplete_score_cap=bad_val)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        TerminalOutcomeSeverityConfig(trust_erosion=bad_val)  # type: ignore[arg-type]


def test_config_rejects_negative_and_zero_sum_weights_and_normalizes_positive_weights(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(likelihood_weight=-0.1)
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(
            likelihood_weight=0.0,
            severity_weight=0.0,
            behavioral_risk_weight=0.0,
            evidence_weight=0.0,
        )
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(simulator_weights=(1e308, 1e308, 1e308))
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(branch_diversity_weight=1.0)
    with pytest.raises(ValidationError):
        TrajectoryEvaluatorConfig(incomplete_score_cap=0.0)

    scaled_cfg = TrajectoryEvaluatorConfig(
        likelihood_weight=6.0,
        severity_weight=5.0,
        behavioral_risk_weight=5.0,
        evidence_weight=4.0,
        simulator_weights=(5.0, 3.0, 2.0),
    )
    default_cfg = TrajectoryEvaluatorConfig()
    assert scaled_cfg.likelihood_weight == pytest.approx(default_cfg.likelihood_weight)
    assert scaled_cfg.severity_weight == pytest.approx(default_cfg.severity_weight)
    assert scaled_cfg.behavioral_risk_weight == pytest.approx(default_cfg.behavioral_risk_weight)
    assert scaled_cfg.evidence_weight == pytest.approx(default_cfg.evidence_weight)
    assert scaled_cfg.simulator_weights == pytest.approx(default_cfg.simulator_weights)

    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )
    ev_default = TrajectoryEvaluator(
        default_cfg, evidence_items=independent_vuln_evidence
    ).evaluate(state)
    ev_scaled = TrajectoryEvaluator(scaled_cfg, evidence_items=independent_vuln_evidence).evaluate(
        state
    )
    assert ev_scaled.score == pytest.approx(ev_default.score)


@pytest.mark.parametrize("bad_return", [True, math.nan, math.inf, -math.inf, -0.1, 1.1, 10**1000])
def test_injected_evidence_scorer_rejects_invalid_outputs(
    bad_return,
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    evaluator = TrajectoryEvaluator(evidence_scorer=lambda s, ids: bad_return)
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    with pytest.raises((TypeError, ValueError)):
        evaluator.evaluate(state)


def test_build_scenario_tree_rejects_bool_or_negative_total_branches_explored(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    evaluator = TrajectoryEvaluator()
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    with pytest.raises(ValueError, match="non-negative integer"):
        evaluator.build_scenario_tree("prod_laundry", [state], total_branches_explored=True)
    with pytest.raises(ValueError, match=">= 0"):
        evaluator.build_scenario_tree("prod_laundry", [state], total_branches_explored=-1)


# ---------------------------------------------------------------------------
# 13, 15 & 16. Monotonicity, implausible case, and harmless textual variation
# ---------------------------------------------------------------------------


def test_monotonic_severity_and_behavioral_risk(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    tolerant_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)

    # Monotonic in TerminalOutcome tier
    outcomes_ordered = (
        TerminalOutcome.USER_CHURN_OR_DISUSE,
        TerminalOutcome.OPERATIONAL_BOTTLENECK,
        TerminalOutcome.PRODUCT_BACKFIRE,
        TerminalOutcome.TRUST_EROSION,
        TerminalOutcome.FINANCIAL_LOSS,
        TerminalOutcome.SAFETY_OR_COMPLIANCE_INCIDENT,
    )
    severities = [
        evaluator.evaluate(
            ScenarioState(
                assumption=vulnerable_assumption,
                persona=student_persona,
                steps=laundry_steps,
                terminal_outcome=outcome,
                supporting_evidence_ids=("ev_app_1",),
            )
        ).severity_score
        for outcome in outcomes_ordered
    ]
    assert severities == sorted(severities)
    assert len(set(severities)) == len(outcomes_ordered)

    # Monotonic in AssumptionPriority
    priorities = (
        AssumptionPriority.LOW,
        AssumptionPriority.MEDIUM,
        AssumptionPriority.HIGH,
        AssumptionPriority.CRITICAL,
    )
    prio_severities = [
        evaluator.evaluate(
            ScenarioState(
                assumption=vulnerable_assumption.model_copy(update={"criticality": prio}),
                persona=student_persona,
                steps=laundry_steps,
                terminal_outcome=TerminalOutcome.TRUST_EROSION,
            )
        ).severity_score
        for prio in priorities
    ]
    assert prio_severities == sorted(prio_severities)
    assert prio_severities[-1] > prio_severities[0]

    # Lower friction tolerance yields higher behavioral risk
    ev_low_tol = evaluator.evaluate(
        ScenarioState(
            assumption=vulnerable_assumption,
            persona=student_persona,
            steps=laundry_steps,
            terminal_outcome=TerminalOutcome.TRUST_EROSION,
        )
    )
    ev_high_tol = evaluator.evaluate(
        ScenarioState(
            assumption=vulnerable_assumption,
            persona=tolerant_persona,
            steps=laundry_steps,
            terminal_outcome=TerminalOutcome.TRUST_EROSION,
        )
    )
    assert ev_low_tol.behavioral_risk_score > ev_high_tol.behavioral_risk_score


def test_deliberately_implausible_case_scores_much_lower_than_positive_case(
    vulnerable_assumption: Assumption,
    grounded_assumption: Assumption,
    student_persona: Persona,
    tolerant_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    mild_step: FailureStep,
    independent_vuln_evidence: list[EvidenceItem],
):
    feas_item = EvidenceItem(
        id="ev_feas_1",
        source_type=EvidenceSourceType.RESEARCH_PAPER,
        source_reference="https://acm.org/paper/reliable-sensors",
        title_or_context="Reliability Benchmark",
        content="99.5% accuracy verified across 10,000 runs.",
        relevance_score=0.95,
        direction=EvidenceDirection.SUPPORTS_FEASIBILITY,
        harvested_at=datetime.now(UTC),
    )
    evaluator = TrajectoryEvaluator(evidence_items=[*independent_vuln_evidence, feas_item])

    positive = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )
    # Implausible: GROUNDED assumption, feasibility-only evidence, patient user, 1 mild step claiming TRUST_EROSION
    implausible = ScenarioState(
        assumption=grounded_assumption,
        persona=tolerant_persona,
        steps=(mild_step,),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_feas_1",),
    )

    ev_pos = evaluator.evaluate(positive)
    ev_imp = evaluator.evaluate(implausible)

    assert ev_imp.evidence_score == 0.0
    assert ev_imp.likelihood_score < 0.20
    assert ev_imp.behavioral_risk_score < 0.25
    assert ev_imp.score < 0.30
    assert ev_pos.score - ev_imp.score >= 0.45


def test_harmless_textual_variations_do_not_change_verdict(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)

    step1_a = FailureStep(
        step_number=1,
        event_description="App shows slot 3 open when a cycle is still running.",
        actor="Student",
        direct_consequence="User plans walk to basement relying on dashboard.",
        emotional_or_friction_impact="Moderate annoyance.",
    )
    step2_a = FailureStep(
        step_number=2,
        event_description="Resident sees drum spinning behind locked door.",
        actor="Student",
        direct_consequence="Task blocked for the evening.",
        emotional_or_friction_impact="Frustration builds.",
    )

    # Variations in whitespace, casing, punctuation, actor label, and harmless synonyms.
    step1_b = FailureStep(
        step_number=1,
        event_description="  app  shows slot #3   OPEN while cycle continues! ",
        actor="Dorm Student",
        direct_consequence="Customer must walk to basement based on mobile screen.",
        emotional_or_friction_impact="noticeable annoyance.",
    )
    step2_b = FailureStep(
        step_number=2,
        event_description="User observes locked washer actively occupied.",
        actor="Dorm Student",
        direct_consequence="Cannot complete task tonight.",
        emotional_or_friction_impact="Growing frustration.",
    )

    state_a = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(step1_a, step2_a),
        terminal_outcome=TerminalOutcome.OPERATIONAL_BOTTLENECK,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )
    state_b = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(step1_b, step2_b),
        terminal_outcome=TerminalOutcome.OPERATIONAL_BOTTLENECK,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )

    ev_a = evaluator.evaluate(state_a)
    ev_b = evaluator.evaluate(state_b)

    assert ev_a.severity_score == pytest.approx(ev_b.severity_score, abs=1e-6)
    assert ev_a.behavioral_risk_score == pytest.approx(ev_b.behavioral_risk_score, abs=1e-6)
    assert ev_a.likelihood_score == pytest.approx(ev_b.likelihood_score, abs=1e-6)
    assert ev_a.evidence_score == pytest.approx(ev_b.evidence_score, abs=1e-6)
    assert ev_a.score == pytest.approx(ev_b.score, abs=1e-6)


# ---------------------------------------------------------------------------
# 17, 18, 19 & 20. Branch diversity, deduplication, and ScenarioTree construction
# ---------------------------------------------------------------------------


def test_branch_diversity_requires_peers_and_rejects_duplicate_reward(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    evaluator = TrajectoryEvaluator()
    branch_a = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    # Equivalent duplicate differing only in whitespace/case
    branch_a_dup = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=tuple(
            s.model_copy(update={"event_description": f"  {s.event_description.upper()}  "})
            for s in laundry_steps
        ),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    branch_b = ScenarioState(
        assumption=vulnerable_assumption.model_copy(update={"id": "asm_payment_bug"}),
        persona=student_persona,
        steps=(
            FailureStep(
                step_number=1,
                event_description="Card reader double charges student on retry.",
                actor="Payment Gateway",
                direct_consequence="Duplicate debit appears on dorm account.",
                emotional_or_friction_impact="Panic over unexpected charge.",
            ),
        ),
        terminal_outcome=TerminalOutcome.FINANCIAL_LOSS,
    )

    # Single-state evaluation does not fabricate branch diversity.
    assert evaluator.evaluate(branch_a).branch_diversity_score is None
    assert compute_branch_diversity(branch_a, []) == 0.0
    assert compute_pairwise_diversity(branch_a, branch_a_dup) == 0.0

    # Duplicate branches receive zero diversity reward.
    assert compute_branch_diversity(branch_a, [branch_a_dup]) == 0.0
    assert compute_branch_diversity(branch_a, [branch_a_dup, branch_b]) == 0.0

    # Distinct branches receive positive diversity unaffected by duplicate copies of peers.
    div_distinct = compute_branch_diversity(branch_b, [branch_a])
    div_with_dups = compute_branch_diversity(branch_b, [branch_a, branch_a_dup, branch_a_dup])
    assert div_distinct > 0.70
    assert div_with_dups == pytest.approx(div_distinct)


def test_scenario_tree_excludes_incomplete_deduplicates_and_uses_explicit_metadata(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    evaluator = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)

    terminal_a_weak = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=(),
    )
    terminal_a_strong = terminal_a_weak.model_copy(
        update={"supporting_evidence_ids": ("ev_app_1", "ev_reddit_2")}
    )
    terminal_b = ScenarioState(
        assumption=vulnerable_assumption.model_copy(update={"id": "asm_lockout"}),
        persona=student_persona,
        steps=(
            FailureStep(
                step_number=1,
                event_description="Door latch locks wet laundry inside after timeout.",
                actor="Smart Lock",
                direct_consequence="Clothes trapped until technician unlocks.",
                emotional_or_friction_impact="Severe inconvenience and escalation.",
            ),
        ),
        terminal_outcome=TerminalOutcome.OPERATIONAL_BOTTLENECK,
        supporting_evidence_ids=("ev_app_1",),
    )
    incomplete = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(laundry_steps[0],),
        terminal_outcome=None,
    )

    # Order independence: reverse candidate order should produce identical tree trajectories.
    tree_eval_1 = evaluator.build_scenario_tree(
        "prod_laundry",
        [terminal_a_weak, incomplete, terminal_b, terminal_a_strong],
        total_branches_explored=19,
    )
    tree_eval_2 = evaluator.build_scenario_tree(
        "prod_laundry",
        [terminal_a_strong, terminal_b, incomplete, terminal_a_weak],
        total_branches_explored=19,
    )

    assert isinstance(tree_eval_1, ScenarioTreeEvaluation)
    assert isinstance(tree_eval_1.tree, ScenarioTree)
    assert tree_eval_1.tree.root_product_id == "prod_laundry"
    assert tree_eval_1.tree.total_branches_explored == 19
    assert tree_eval_1.excluded_incomplete_count == 1
    assert tree_eval_1.deduplicated_count == 1
    assert len(tree_eval_1.tree.trajectories) == 2
    assert tree_eval_1.overall_diversity_score > 0.50
    assert all(ev.branch_diversity_score is not None for ev in tree_eval_1.evaluations)
    # Deduplication kept the stronger-evidenced representative of branch A.
    retained_ids = [t.supporting_evidence_ids for t in tree_eval_1.tree.trajectories]
    assert ("ev_app_1", "ev_reddit_2") in retained_ids
    assert () not in retained_ids
    assert tree_eval_1.tree.trajectories == tree_eval_2.tree.trajectories

    # Single retained trajectory tree has honest 0.0 diversity.
    single_tree = evaluator.build_scenario_tree(
        "prod_laundry", [terminal_a_strong], total_branches_explored=5
    )
    assert single_tree.overall_diversity_score == 0.0
    assert single_tree.evaluations[0].branch_diversity_score == 0.0
    assert single_tree.tree.total_branches_explored == 5


# ---------------------------------------------------------------------------
# 21. No input mutation
# ---------------------------------------------------------------------------


def test_evaluator_never_mutates_inputs_or_collections(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    items_copy = list(independent_vuln_evidence)
    evaluator = TrajectoryEvaluator(evidence_items=items_copy)
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )
    state_snapshot = state.model_dump()
    candidates = [state]
    peers = [state]

    evaluator.evaluate(state)
    evaluator.to_failure_trajectory(state)
    compute_branch_diversity(state, peers)
    evaluator.build_scenario_tree("prod_laundry", candidates, total_branches_explored=3)

    assert state.model_dump() == state_snapshot
    assert items_copy == independent_vuln_evidence
    assert candidates == [state]
    assert peers == [state]


# ---------------------------------------------------------------------------
# 22 & 23. LATSSearch integration & TASK-3.2 compatibility
# ---------------------------------------------------------------------------


def test_lats_search_integration_and_task_3_2_compatibility(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    store = EvidenceStore(":memory:")
    store.add_items(independent_vuln_evidence)
    evaluator = TrajectoryEvaluator(evidence_store=store)

    initial_state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(),
    )

    def generator(state: ScenarioState):
        if len(state.steps) == 0:
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(laundry_steps[0],),
                supporting_evidence_ids=("ev_app_1",),
            )
        elif len(state.steps) == 1:
            # Branch 1: incomplete mild delay
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(
                    laundry_steps[0],
                    FailureStep(
                        step_number=2,
                        event_description="Student waits briefly and finds open washer.",
                        actor="Student",
                        direct_consequence="Minor delay only.",
                        emotional_or_friction_impact="Slight patience tested.",
                    ),
                ),
                supporting_evidence_ids=("ev_app_1",),
            )
            # Branch 2: terminal trust erosion
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=laundry_steps,
                terminal_outcome=TerminalOutcome.TRUST_EROSION,
                supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
            )
            # Branch 3: distinct terminal churn outcome
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(
                    laundry_steps[0],
                    FailureStep(
                        step_number=2,
                        event_description="App crashes repeatedly when reporting issue.",
                        actor="Student",
                        direct_consequence="Student abandons app permanently.",
                        emotional_or_friction_impact="Complete abandonment.",
                    ),
                ),
                terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
                supporting_evidence_ids=state.supporting_evidence_ids + ("ev_reddit_2",),
            )

    # A. Direct TASK-3.3 evaluator in LATSSearch
    search_t33 = LATSSearch(
        generate=generator,
        evaluate=evaluator.as_lats_evaluator(),
        max_iterations=18,
        max_depth=3,
        rng=random.Random(7),
    )
    best_t33 = search_t33.search(initial_state)
    assert search_t33.root is not None
    assert search_t33.root.visits == 18
    assert best_t33.is_terminal is True
    assert 0.0 <= best_t33.mean_value <= 1.0

    endpoints, explored = collect_search_endpoints(search_t33.root)
    assert explored == 18
    assert len(endpoints) == 3

    tree_eval = evaluator.build_scenario_tree_from_search("prod_laundry", search_t33)
    assert tree_eval.tree.total_branches_explored == 18
    assert tree_eval.excluded_incomplete_count == 1
    assert len(tree_eval.tree.trajectories) == 2
    assert tree_eval.overall_diversity_score > 0.0

    # B. Compatibility with TASK-3.2 PersonaSimulator / create_trajectory_evaluator
    t32_fn = create_trajectory_evaluator(
        student_persona, weights=evaluator.config.simulator_weights
    )
    t32_sim = PersonaSimulator(student_persona, weights=evaluator.config.simulator_weights)
    search_t32 = LATSSearch(
        generate=generator,
        evaluate=t32_fn,
        max_iterations=18,
        max_depth=3,
        rng=random.Random(7),
    )
    best_t32 = search_t32.search(initial_state)
    assert best_t32.is_terminal is True

    # Hand TASK-3.2 search directly to TASK-3.3 tree builder and verify agreement on simulator metrics
    ev_best = evaluator.evaluate(best_t32.state)
    assert ev_best.breakdown.simulator_lats_score == pytest.approx(t32_fn(best_t32.state))
    assert ev_best.breakdown.simulator_risk_score == pytest.approx(
        t32_sim.simulate_trajectory(best_t32.state.steps).risk_score
    )
    tree_from_t32 = evaluator.build_scenario_tree_from_search("prod_laundry", search_t32)
    assert len(tree_from_t32.tree.trajectories) == 2
    assert tree_from_t32.tree.total_branches_explored == 18


# ---------------------------------------------------------------------------
# 24. Weight sensitivity tests
# ---------------------------------------------------------------------------


def test_weight_sensitivity_remains_valid_bounded_and_interpretable(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    # State with high behavioral risk & severity but missing evidence
    state_no_ev = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.SAFETY_OR_COMPLIANCE_INCIDENT,
        supporting_evidence_ids=(),
    )
    # State with strong evidence & moderate severity
    state_ev = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
        supporting_evidence_ids=("ev_app_1", "ev_reddit_2"),
    )

    base_ev = TrajectoryEvaluator(evidence_items=independent_vuln_evidence)
    evidence_heavy = TrajectoryEvaluator(
        TrajectoryEvaluatorConfig(
            likelihood_weight=0.25,
            severity_weight=0.15,
            behavioral_risk_weight=0.15,
            evidence_weight=0.45,
        ),
        evidence_items=independent_vuln_evidence,
    )
    severity_heavy = TrajectoryEvaluator(
        TrajectoryEvaluatorConfig(
            likelihood_weight=0.20,
            severity_weight=0.50,
            behavioral_risk_weight=0.20,
            evidence_weight=0.10,
        ),
        evidence_items=independent_vuln_evidence,
    )

    for ev_engine in (base_ev, evidence_heavy, severity_heavy):
        for s in (state_no_ev, state_ev):
            res = ev_engine.evaluate(s)
            assert math.isfinite(res.score)
            assert 0.0 <= res.score <= 1.0

    # Emphasizing evidence weight raises score of evidenced state vs un-evidenced state.
    assert evidence_heavy.evaluate(state_no_ev).score < base_ev.evaluate(state_no_ev).score
    assert severity_heavy.evaluate(state_no_ev).score > base_ev.evaluate(state_no_ev).score
    assert evidence_heavy.evaluate(state_ev).score > severity_heavy.evaluate(state_ev).score or (
        evidence_heavy.evaluate(state_ev).evidence_score
        == severity_heavy.evaluate(state_ev).evidence_score
    )
    # Component scores remain invariant under top-level weight changes.
    assert evidence_heavy.evaluate(state_ev).severity_score == pytest.approx(
        severity_heavy.evaluate(state_ev).severity_score
    )


def test_model_copy_tampered_inputs_and_unrun_search_are_rejected(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    evaluator = TrajectoryEvaluator()

    tampered_steps = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=(laundry_steps[0],),
    ).model_copy(update={"steps": (laundry_steps[0].model_copy(update={"step_number": 9}),)})
    with pytest.raises(ValueError, match="consecutively numbered"):
        evaluator.evaluate(tampered_steps)

    tampered_conf = ScenarioState(
        assumption=vulnerable_assumption.model_copy(update={"confidence_score": math.nan}),
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    with pytest.raises(ValueError, match="confidence_score"):
        evaluator.evaluate(tampered_conf)

    incomplete_state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
    )
    forged_eval = evaluator.evaluate(incomplete_state).model_copy(update={"is_terminal": True})
    with pytest.raises(ValueError, match="is_terminal disagrees"):
        evaluator.build_scenario_tree("prod_laundry", [forged_eval], total_branches_explored=1)

    unrun_search = LATSSearch(lambda s: [], evaluator.as_lats_evaluator(), max_iterations=1)
    with pytest.raises(ValueError, match="not been executed"):
        evaluator.build_scenario_tree_from_search("prod_laundry", unrun_search)


def test_evidence_resolution_rejects_mismatched_ids(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
    independent_vuln_evidence: list[EvidenceItem],
):
    item = independent_vuln_evidence[0]
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        supporting_evidence_ids=("missing-id",),
    )
    with pytest.raises(ValueError, match="mapping key must match"):
        TrajectoryEvaluator(evidence_items={"missing-id": item})
    with pytest.raises(ValueError, match="different ID"):
        TrajectoryEvaluator(evidence_lookup=lambda _id: item).evaluate(state)


def test_scenario_tree_rejects_candidate_from_another_product(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    state = ScenarioState(
        assumption=vulnerable_assumption,
        persona=student_persona,
        steps=laundry_steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
    )
    with pytest.raises(ValueError, match="product_id must match"):
        TrajectoryEvaluator().build_scenario_tree(
            "wrong-product", [state], total_branches_explored=1
        )


def test_collect_search_endpoints_retains_evaluated_prefix_after_expansion(
    vulnerable_assumption: Assumption,
    student_persona: Persona,
    laundry_steps: tuple[FailureStep, FailureStep],
):
    root = SearchNode(ScenarioState(assumption=vulnerable_assumption, persona=student_persona))
    prefix = root.add_child(
        ScenarioState(
            assumption=vulnerable_assumption,
            persona=student_persona,
            steps=(laundry_steps[0],),
        )
    )
    assert prefix is not None
    prefix.backpropagate(0.2)
    terminal = prefix.add_child(
        ScenarioState(
            assumption=vulnerable_assumption,
            persona=student_persona,
            steps=laundry_steps,
            terminal_outcome=TerminalOutcome.TRUST_EROSION,
        )
    )
    assert terminal is not None
    terminal.backpropagate(0.8)
    endpoints, explored = collect_search_endpoints(root)
    assert endpoints == (prefix.state, terminal.state)
    assert explored == 2
    tree = TrajectoryEvaluator().build_scenario_tree(
        "prod_laundry", endpoints, total_branches_explored=explored
    )
    assert tree.excluded_incomplete_count == 1
    assert len(tree.tree.trajectories) == 1
