"""BDD coverage of quantitative benchmark metrics and ground truth recall."""

from __future__ import annotations

from pytest_bdd import given, scenarios, then, when

from benchmarks.metrics import (
    compute_compounding_depth,
    compute_ground_truth_recall,
)
from benchmarks.run_evals import _score_ground_truth, run_benchmark_product
from prism.contracts.product import ProductIdea
from prism.contracts.scenario import FailureStep, FailureTrajectory, TerminalOutcome
from prism.memory.evidence_store import EvidenceStore
from prism.providers.mock import MockLLMProvider
from prism.tools.mock_search import MockSearchTool

scenarios("../features/benchmark_evaluation.feature")


@given(
    "a benchmark product with held-out ground truth failure modes",
    target_fixture="bench_context",
)
def given_bench_context():
    product = ProductIdea(
        id="prod_feeder_test",
        name="Smart Pet Feeder Test",
        one_liner="Automated feeder with anti-jam sensor.",
        description="Feeds pets portion-controlled meals and alerts on jam.",
    )
    ground_truth = [
        {
            "id": "gt_motor",
            "description": "Rotary auger motor stalls when using large or non-uniform kibble pellets.",
            "verification_criteria": ["motor", "jam"],
        },
        {
            "id": "gt_sensor",
            "description": "Optical anti-jam sensor lens accumulates kibble dust and triggers false blockage alarms.",
            "verification_criteria": ["sensor", "dust"],
        },
    ]
    return {
        "product": product,
        "ground_truth": ground_truth,
    }


@when("the evaluation runner benchmarks PRISM multi-stage against the baseline")
def when_run_benchmark(bench_context):
    product = bench_context["product"]
    gt = bench_context["ground_truth"]
    with EvidenceStore(":memory:") as store:
        search_tool = MockSearchTool([])
        card = run_benchmark_product(
            product=product,
            provider=MockLLMProvider(),
            evidence_store=store,
            search_tool=search_tool,
        )
        scored_card = _score_ground_truth(card, gt)
        bench_context["card"] = scored_card


@then("the scorecard computes taxonomy diversity entropy and dimension coverage")
def then_diversity_entropy(bench_context):
    card = bench_context["card"]
    assert card.prism_scores.taxonomy_entropy >= 0.0
    assert 0.0 <= card.prism_scores.category_coverage_ratio <= 1.0


@then("compounding failure depth and cascading ratios are evaluated")
def then_compounding_depth(bench_context):
    trajectories = [
        FailureTrajectory(
            id="t1",
            trigger_assumption_id="a1",
            title="Optical sensor dust blockage",
            terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
            severity=0.8,
            plausibility_score=0.7,
            steps=(
                FailureStep(
                    step_number=1,
                    actor="User",
                    event_description="Fails to clean optical lens",
                    direct_consequence="Dust buildup obscures beam",
                    emotional_or_friction_impact="Decreased reliability expectation",
                ),
                FailureStep(
                    step_number=2,
                    actor="Feeder",
                    event_description="Sensor falsely reports jam",
                    direct_consequence="Feeder stops dispensing",
                    emotional_or_friction_impact="Severe user anxiety and wasted meal",
                ),
            ),
        )
    ]
    depth_res = compute_compounding_depth(trajectories)
    assert depth_res.average_depth == 2.0
    assert depth_res.cascading_ratio == 1.0


@then("real failure recall is calculated against the ground-truth benchmark key")
def then_recall_scored(bench_context):
    card = bench_context["card"]
    gt = bench_context["ground_truth"]
    recall_res = compute_ground_truth_recall(card.prism_scores.trace.get("trajectories", []), gt)
    assert 0.0 <= recall_res["recall_rate"] <= 1.0
