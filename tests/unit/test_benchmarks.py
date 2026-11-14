"""Unit and integration tests for PRISM Benchmark Evaluation Suite (TASK-6.1 & TASK-6.2)."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pytest

from benchmarks.metrics import (
    ALL_CATEGORIES,
    NUM_CATEGORIES,
    aggregate_comparative_scorecards,
    compare_systems,
    compute_compounding_depth,
    compute_evidence_grounding_rate,
    compute_hallucination_rate,
    compute_taxonomy_diversity,
    create_system_scorecard,
)
from benchmarks.run_evals import (
    load_curated_analog_evidence,
    main,
    run_benchmark_product,
    run_benchmarks,
)
from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
)
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
)
from prism.contracts.scenario import (
    FailureStep,
    FailureTrajectory,
    TerminalOutcome,
)
from prism.harness.eval_runner import BenchmarkHarness
from prism.memory.evidence_store import EvidenceStore
from prism.providers import MockLLMProvider
from prism.simulator.critic import (
    CritiqueCode,
    CritiqueFinding,
    TrajectoryCritique,
    TreeCritique,
)
from prism.tools.mock_search import MockSearchTool

# ---------------------------------------------------------------------------
# Metrics Suite Unit Tests (TASK-6.2)
# ---------------------------------------------------------------------------


def test_taxonomy_diversity_empty():
    """Empty sequence of assumptions should return zero entropy and zero coverage."""
    res = compute_taxonomy_diversity([])
    assert res.total_assumptions == 0
    assert res.covered_categories == 0
    assert res.coverage_ratio == 0.0
    assert res.shannon_entropy == 0.0
    assert res.normalized_entropy == 0.0
    assert all(count == 0 for count in res.category_counts.values())


def test_taxonomy_diversity_single_category():
    """All assumptions in one category should yield zero entropy and 1/6 coverage."""
    assumptions = [
        Assumption(
            id=f"a_{i}",
            product_id="p1",
            category=AssumptionCategory.USER_BEHAVIOR,
            statement=f"Behavior assumption {i}",
        )
        for i in range(5)
    ]
    res = compute_taxonomy_diversity(assumptions)
    assert res.total_assumptions == 5
    assert res.covered_categories == 1
    assert res.coverage_ratio == pytest.approx(1.0 / 6.0)
    assert res.shannon_entropy == 0.0
    assert res.normalized_entropy == 0.0
    assert res.category_counts[AssumptionCategory.USER_BEHAVIOR.value] == 5


def test_taxonomy_diversity_uniform_distribution():
    """Uniform distribution across all 6 categories yields maximum normalized entropy (1.0)."""
    assumptions = [
        Assumption(
            id=f"a_{cat.value}",
            product_id="p1",
            category=cat,
            statement=f"Assumption for {cat.value}",
        )
        for cat in ALL_CATEGORIES
    ]
    res = compute_taxonomy_diversity(assumptions)
    assert res.total_assumptions == NUM_CATEGORIES
    assert res.covered_categories == NUM_CATEGORIES
    assert res.coverage_ratio == 1.0
    # H = - sum( (1/6) * ln(1/6) ) = ln(6)
    assert res.shannon_entropy == pytest.approx(math.log(NUM_CATEGORIES), rel=1e-3)
    assert res.normalized_entropy == pytest.approx(1.0, rel=1e-3)


def test_taxonomy_diversity_input_flexibility():
    """Accepts Assumption contracts, AssumptionCategory enums, and raw strings."""
    items: list[Assumption | AssumptionCategory | str] = [
        Assumption(
            id="a1",
            product_id="p1",
            category=AssumptionCategory.TRUST_AND_PERCEPTION,
            statement="Trust assumption",
        ),
        AssumptionCategory.USER_BEHAVIOR,
        "OPERATIONS_AND_SCALABILITY",
        "functionality_edge_cases",
    ]
    res = compute_taxonomy_diversity(items)
    assert res.total_assumptions == 4
    assert res.covered_categories == 4
    assert res.coverage_ratio == pytest.approx(4.0 / 6.0)
    assert res.normalized_entropy > 0.0


def test_compounding_depth_empty():
    """Empty trajectory input returns zeroed depth metrics."""
    res = compute_compounding_depth([])
    assert res.total_trajectories == 0
    assert res.average_depth == 0.0
    assert res.max_depth == 0
    assert res.min_depth == 0
    assert res.cascading_ratio == 0.0


def test_compounding_depth_calculations():
    """Computes correct step-depth distribution and cascading ratio."""

    def make_traj(steps_count: int, tid: str) -> FailureTrajectory:
        steps = tuple(
            FailureStep(
                step_number=i,
                actor="Actor",
                event_description=f"Event {i}",
                direct_consequence=f"Consequence {i}",
                emotional_or_friction_impact=f"Impact {i}",
            )
            for i in range(1, steps_count + 1)
        )
        return FailureTrajectory(
            id=tid,
            trigger_assumption_id="asm1",
            title=f"Trajectory with {steps_count} steps",
            steps=steps,
            terminal_outcome=TerminalOutcome.TRUST_EROSION,
            severity=0.8,
            plausibility_score=0.8,
            supporting_evidence_ids=(),
        )

    trajectories = [
        make_traj(1, "t1"),  # 1 step (shallow)
        make_traj(2, "t2"),  # 2 steps (cascading)
        make_traj(3, "t3"),  # 3 steps (cascading)
    ]

    res = compute_compounding_depth(trajectories)
    assert res.total_trajectories == 3
    assert res.average_depth == pytest.approx(2.0)
    assert res.max_depth == 3
    assert res.min_depth == 1
    # 2 out of 3 have steps >= 2
    assert res.cascading_ratio == pytest.approx(2.0 / 3.0, rel=1e-3)


def test_evidence_grounding_rate():
    """Verifies citation verification against EvidenceStore and Reflexion critique audit."""
    store = EvidenceStore(":memory:")
    valid_ev = EvidenceItem(
        id="ev_valid",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://example.com/review",
        title_or_context="User Review",
        content="Sensor was broken.",
        relevance_score=0.95,
        direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        harvested_at=datetime.now(UTC),
    )
    store.add_item(valid_ev)

    step = FailureStep(
        step_number=1,
        actor="User",
        event_description="Event",
        direct_consequence="Consequence",
        emotional_or_friction_impact="Impact",
    )

    t_grounded = FailureTrajectory(
        id="t_grounded",
        trigger_assumption_id="a1",
        title="Grounded Trajectory",
        steps=(step,),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.8,
        supporting_evidence_ids=("ev_valid",),
    )
    t_uncited = FailureTrajectory(
        id="t_uncited",
        trigger_assumption_id="a1",
        title="Uncited Trajectory",
        steps=(step,),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.8,
        supporting_evidence_ids=(),
    )
    t_missing_ref = FailureTrajectory(
        id="t_missing_ref",
        trigger_assumption_id="a1",
        title="Missing Reference Trajectory",
        steps=(step,),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.8,
        supporting_evidence_ids=("ev_nonexistent",),
    )

    # 1 out of 3 is grounded
    rate = compute_evidence_grounding_rate(
        [t_grounded, t_uncited, t_missing_ref], evidence_store=store
    )
    assert rate == pytest.approx(1.0 / 3.0, rel=1e-3)


def test_evidence_grounding_rate_with_critique_flag():
    """Trajectory flagged with contradictory or missing evidence should not count as grounded."""
    store = EvidenceStore(":memory:")
    ev = EvidenceItem(
        id="ev_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://example.com/rev",
        title_or_context="Rev",
        content="Valid content.",
        relevance_score=0.9,
        harvested_at=datetime.now(UTC),
    )
    store.add_item(ev)

    step = FailureStep(
        step_number=1,
        actor="User",
        event_description="Event",
        direct_consequence="Consequence",
        emotional_or_friction_impact="Impact",
    )
    t = FailureTrajectory(
        id="t1",
        trigger_assumption_id="a1",
        title="Flagged Trajectory",
        steps=(step,),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.8,
        supporting_evidence_ids=("ev_1",),
    )

    from prism.contracts.evidence import GroundingAssessment, GroundingLevel

    assessment = GroundingAssessment(
        subject_id="t1",
        evidence_items=(ev,),
        grounding_level=GroundingLevel.STRONG_EVIDENCE,
        critique_notes="Flagged",
    )
    critique = TreeCritique(
        product_id="p1",
        trajectories=(
            TrajectoryCritique(
                trajectory_id="t1",
                assessment=assessment,
                resolved_evidence_ids=("ev_1",),
                unresolved_evidence_ids=(),
                findings=(
                    CritiqueFinding(
                        code=CritiqueCode.CONTRADICTORY_EVIDENCE,
                        trajectory_id="t1",
                        detail="Evidence contradicts claim",
                    ),
                ),
            ),
        ),
    )

    rate = compute_evidence_grounding_rate([t], evidence_store=store, critique=critique)
    assert rate == 0.0


def test_hallucination_rate_bounds():
    """Hallucination rate remains bounded in [0.0, 1.0]."""
    assert compute_hallucination_rate(0, 0) == 0.0
    assert compute_hallucination_rate(10, 0) == 0.0
    assert compute_hallucination_rate(10, 10) == 1.0
    assert compute_hallucination_rate(10, 3) == pytest.approx(0.3)


def test_comparative_scorecard_deltas_and_tables():
    """Verifies delta calculations, Markdown formatting, CLI formatting, and JSON serialization."""
    diversity_p = compute_taxonomy_diversity(list(ALL_CATEGORIES))
    depth_p = compute_compounding_depth([2, 3])
    prism = create_system_scorecard(
        system_name="PRISM Multi-Stage",
        grounding_rate=1.0,
        diversity=diversity_p,
        depth=depth_p,
        hallucination_rate=0.0,
    )

    diversity_b = compute_taxonomy_diversity([AssumptionCategory.USABILITY_AND_ACCESSIBILITY])
    depth_b = compute_compounding_depth([1, 1])
    baseline = create_system_scorecard(
        system_name="Baseline LLM (Zero-Shot)",
        grounding_rate=0.0,
        diversity=diversity_b,
        depth=depth_b,
        hallucination_rate=1.0,
    )

    scorecard = compare_systems("p1", "Test Product", prism, baseline)

    assert scorecard.grounding_rate_delta == pytest.approx(1.0)
    assert scorecard.taxonomy_entropy_delta > 0.0
    assert scorecard.category_coverage_delta > 0.0
    assert scorecard.compounding_depth_delta > 0.0
    assert scorecard.cascading_ratio_delta == pytest.approx(1.0)
    assert scorecard.hallucination_reduction == pytest.approx(1.0)

    # Test Markdown formatting
    md = scorecard.format_markdown_table()
    assert "### PRISM vs Baseline Benchmark Scorecard: Test Product" in md
    assert "| **Evidence Grounding Rate** | 0.0% | 100.0% | **+100.0%** |" in md
    assert "Cascading Failure Ratio" in md

    # Test CLI formatting
    cli = scorecard.format_cli_table()
    assert "Benchmark Scorecard: Test Product" in cli
    assert "Evidence Grounding Rate" in cli

    # Test JSON serialization
    d = scorecard.to_dict()
    assert d["product_id"] == "p1"
    assert d["deltas"]["grounding_rate_delta"] == 1.0


def test_aggregate_comparative_scorecards():
    """Aggregating multiple scorecards correctly computes means and sums."""
    div = compute_taxonomy_diversity(list(ALL_CATEGORIES)[:3])
    depth = compute_compounding_depth([2])
    sys_p1 = create_system_scorecard("PRISM", 0.8, div, depth, 0.2)
    sys_b1 = create_system_scorecard("Base", 0.0, div, depth, 1.0)
    sc1 = compare_systems("prod1", "Product 1", sys_p1, sys_b1)

    sys_p2 = create_system_scorecard("PRISM", 1.0, div, depth, 0.0)
    sys_b2 = create_system_scorecard("Base", 0.0, div, depth, 1.0)
    sc2 = compare_systems("prod2", "Product 2", sys_p2, sys_b2)

    agg = aggregate_comparative_scorecards([sc1, sc2])
    assert agg.prism_scores.grounding_rate == pytest.approx(0.9)
    assert agg.baseline_scores.grounding_rate == pytest.approx(0.0)
    assert agg.hallucination_reduction == pytest.approx(0.9)


# ---------------------------------------------------------------------------
# Runner & CLI Integration Tests (TASK-6.1)
# ---------------------------------------------------------------------------


def test_load_curated_analog_evidence():
    """Verifies that analog_evidence.json loads into valid EvidenceItems."""
    items = load_curated_analog_evidence()
    assert len(items) >= 5
    assert any("Laundry" in item.title_or_context for item in items)
    assert any(
        "Backpack" in item.title_or_context or "Luggage" in item.title_or_context for item in items
    )


def test_run_benchmark_product_mock_mode():
    """Executes PRISM and Baseline tracks for a benchmark product deterministically."""
    harness = BenchmarkHarness()
    products = harness.load_benchmark_products()
    assert len(products) >= 2

    laundry = products[0]
    provider = MockLLMProvider()
    evidence_items = load_curated_analog_evidence()
    tool = MockSearchTool(seeded_items=evidence_items)
    store = EvidenceStore(":memory:")
    for item in evidence_items:
        store.add_item(item)

    scorecard = run_benchmark_product(laundry, provider, store, tool)

    assert scorecard.product_id == laundry.id
    # PRISM should achieve high grounding and depth
    assert scorecard.prism_scores.grounding_rate >= 0.80
    assert scorecard.prism_scores.average_compounding_depth >= 2.0
    assert scorecard.prism_scores.cascading_failure_ratio == 1.0
    assert scorecard.prism_scores.hallucination_rate == 0.0

    # Baseline should exhibit typical zero-shot weaknesses
    assert scorecard.baseline_scores.grounding_rate == 0.0
    assert scorecard.baseline_scores.average_compounding_depth == 1.0
    assert scorecard.baseline_scores.cascading_failure_ratio == 0.0
    assert scorecard.baseline_scores.hallucination_rate == 1.0

    # Comparative deltas
    assert scorecard.grounding_rate_delta >= 0.80
    assert scorecard.compounding_depth_delta >= 1.0
    assert scorecard.hallucination_reduction == 1.0


def test_run_benchmarks_end_to_end(tmp_path: Path):
    """Executes full benchmark suite across all reference products and verifies saved outputs."""
    scorecards, aggregate = run_benchmarks(
        products_path=None,
        provider_type="mock",
        output_dir=tmp_path,
        output_format="table",
    )

    assert len(scorecards) >= 2
    assert aggregate.prism_scores.grounding_rate >= 0.80
    assert aggregate.baseline_scores.grounding_rate == 0.0

    # Verify saved files
    saved_json = list(tmp_path.glob("benchmark_scorecard_*.json"))
    saved_md = list(tmp_path.glob("benchmark_scorecard_*.md"))
    assert len(saved_json) == 1
    assert len(saved_md) == 1

    content = json.loads(saved_json[0].read_text(encoding="utf-8"))
    assert "aggregate" in content
    assert len(content["products_evaluated"]) >= 2


def test_run_evals_cli_main(tmp_path: Path):
    """Verifies CLI argument parsing and execution with exit code 0."""
    exit_code = main(["--provider", "mock", "--output-dir", str(tmp_path), "--format", "json"])
    assert exit_code == 0
