"""BDD step definitions for LATS -> Persona Simulation -> Value Evaluation -> ScenarioTree."""

from __future__ import annotations

import random
from datetime import UTC, datetime

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.evidence import EvidenceDirection, EvidenceItem, EvidenceSourceType
from prism.contracts.product import Persona
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome
from prism.explorer import LATSSearch, ScenarioState, TrajectoryEvaluator, collect_search_endpoints
from prism.memory.evidence_store import EvidenceStore

scenarios("../features/trajectory_evaluation.feature")


@pytest.fixture
def eval_context():
    return {"store": EvidenceStore(":memory:")}


@given(parsers.parse('a vulnerable assumption "{statement}"'))
def given_assumption(eval_context, statement: str):
    eval_context["assumption"] = Assumption(
        id="asm_bdd_vacancy",
        product_id="prod_laundry_bdd",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement=statement,
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.VULNERABLE,
        confidence_score=0.90,
    )


@given(parsers.parse("a dorm student persona with friction tolerance {tolerance:f}"))
def given_persona(eval_context, tolerance: float):
    eval_context["persona"] = Persona(
        id="p_bdd_student",
        name="Dorm Student",
        role_or_context="8th floor dorm resident",
        friction_tolerance=tolerance,
    )


@given("an evidence store containing two independent vulnerability reports")
def given_evidence(eval_context):
    now = datetime.now(UTC)
    store: EvidenceStore = eval_context["store"]
    store.add_items(
        [
            EvidenceItem(
                id="ev_bdd_1",
                source_type=EvidenceSourceType.APP_REVIEWS,
                source_reference="https://apps.apple.com/app/laundry/id1",
                title_or_context="App Reviews",
                content="Walked downstairs with laundry basket and washer was occupied.",
                relevance_score=0.94,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
                harvested_at=now,
            ),
            EvidenceItem(
                id="ev_bdd_2",
                source_type=EvidenceSourceType.FORUM_COMMUNITY,
                source_reference="https://reddit.com/r/campus/comments/99/laundry",
                title_or_context="Campus Forum",
                content="Sensor disconnect causes stale availability and wasted trips.",
                relevance_score=0.90,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
                harvested_at=now,
            ),
        ]
    )


@when("LATS explores branching failure cascades including terminal and incomplete endpoints")
def when_run_lats_and_evaluate(eval_context):
    evaluator = TrajectoryEvaluator(evidence_store=eval_context["store"])
    eval_context["evaluator"] = evaluator

    step1 = FailureStep(
        step_number=1,
        event_description="App indicates Machine 3 is vacant; student walks downstairs.",
        actor="Student",
        direct_consequence="Physical effort spent reaching laundry room.",
        emotional_or_friction_impact="Expects vacant machine.",
    )
    step2_trust = FailureStep(
        step_number=2,
        event_description="Student finds Machine 3 spinning and cannot wash clothes.",
        actor="Student",
        direct_consequence="Wasted physical trip carrying heavy basket.",
        emotional_or_friction_impact="Severe frustration and trust collapse.",
    )
    step2_bottleneck = FailureStep(
        step_number=2,
        event_description="Door latch keeps machine jammed after false sensor reset.",
        actor="Smart Lock",
        direct_consequence="Queue backs up across dorm floor.",
        emotional_or_friction_impact="Operational delay and complaints.",
    )
    step2_incomplete = FailureStep(
        step_number=2,
        event_description="Student pauses briefly before checking second floor.",
        actor="Student",
        direct_consequence="Mild inconvenience only.",
        emotional_or_friction_impact="Minor hesitation.",
    )

    def generate(state: ScenarioState):
        if len(state.steps) == 0:
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(step1,),
                supporting_evidence_ids=("ev_bdd_1",),
            )
        elif len(state.steps) == 1:
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(step1, step2_trust),
                terminal_outcome=TerminalOutcome.TRUST_EROSION,
                supporting_evidence_ids=("ev_bdd_1", "ev_bdd_2"),
            )
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(step1, step2_bottleneck),
                terminal_outcome=TerminalOutcome.OPERATIONAL_BOTTLENECK,
                supporting_evidence_ids=state.supporting_evidence_ids + ("ev_bdd_2",),
            )
            yield ScenarioState(
                assumption=state.assumption,
                persona=state.persona,
                steps=(step1, step2_incomplete),
                terminal_outcome=None,
                supporting_evidence_ids=("ev_bdd_1",),
            )

    initial_state = ScenarioState(
        assumption=eval_context["assumption"],
        persona=eval_context["persona"],
        steps=(),
    )
    search = LATSSearch(
        generate=generate,
        evaluate=evaluator.as_lats_evaluator(),
        max_iterations=18,
        max_depth=3,
        rng=random.Random(11),
    )
    best_node = search.search(initial_state)
    eval_context["search"] = search
    eval_context["best_node"] = best_node

    endpoints, explored = collect_search_endpoints(search.root)
    eval_context["endpoints"] = endpoints
    eval_context["explored"] = explored

    # Inject an explicit equivalent duplicate of a terminal endpoint to verify deduplication.
    terminal_trust = next(
        ep for ep in endpoints if ep.terminal_outcome == TerminalOutcome.TRUST_EROSION
    )
    duplicate_trust = terminal_trust.model_copy(
        update={
            "steps": tuple(
                s.model_copy(update={"event_description": f"  {s.event_description.upper()} "})
                for s in terminal_trust.steps
            )
        }
    )
    eval_context["tree_eval"] = evaluator.build_scenario_tree(
        "prod_laundry_bdd",
        [*endpoints, duplicate_trust],
        total_branches_explored=explored,
    )


@then("the value evaluator scores terminal branches higher than incomplete cutoffs")
def then_terminal_beats_incomplete(eval_context):
    evaluator: TrajectoryEvaluator = eval_context["evaluator"]
    endpoints: tuple[ScenarioState, ...] = eval_context["endpoints"]
    terminal_scores = [
        evaluator.evaluate(ep).score for ep in endpoints if ep.terminal_outcome is not None
    ]
    incomplete_scores = [
        evaluator.evaluate(ep).score for ep in endpoints if ep.terminal_outcome is None
    ]
    assert terminal_scores and incomplete_scores
    assert min(terminal_scores) > max(incomplete_scores)


@then("incomplete paths are excluded from the constructed ScenarioTree")
def then_incomplete_excluded(eval_context):
    tree_eval = eval_context["tree_eval"]
    assert tree_eval.excluded_incomplete_count == 1
    assert isinstance(tree_eval.tree, ScenarioTree)
    assert all(isinstance(t, FailureTrajectory) for t in tree_eval.tree.trajectories)


@then("equivalent duplicate branches are collapsed while distinct terminal branches are preserved")
def then_dedup_and_preserve(eval_context):
    tree_eval = eval_context["tree_eval"]
    assert tree_eval.deduplicated_count == 1
    assert len(tree_eval.tree.trajectories) == 2
    outcomes = {t.terminal_outcome for t in tree_eval.tree.trajectories}
    assert outcomes == {TerminalOutcome.TRUST_EROSION, TerminalOutcome.OPERATIONAL_BOTTLENECK}


@then(
    "the ScenarioTree preserves explicit exploration counts and computes positive branch diversity"
)
def then_tree_metadata_and_diversity(eval_context):
    tree_eval = eval_context["tree_eval"]
    assert tree_eval.tree.total_branches_explored == eval_context["explored"]
    assert tree_eval.tree.total_branches_explored == 18
    assert tree_eval.overall_diversity_score > 0.0
    assert all(ev.branch_diversity_score is not None for ev in tree_eval.evaluations)
