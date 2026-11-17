"""Unit and integration tests for PRISM Benchmark Evaluation Suite (TASK-6.1 & TASK-6.2)."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import httpx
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
    RiskBatch,
    RiskDraft,
    RiskStepDraft,
    _source_links,
    load_curated_analog_evidence,
    load_verified_evidence_ids,
    main,
    run_baseline_track,
    run_benchmark_product,
    run_benchmarks,
    run_prism_track,
)
from prism.assumption_engine.extractor import AssumptionExtractionBatch, RawAssumptionItem
from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
)
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
)
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.contracts.scenario import (
    FailureStep,
    FailureTrajectory,
    TerminalOutcome,
)
from prism.harness.eval_runner import BenchmarkHarness
from prism.investigator.engine import ReActDecision
from prism.memory.evidence_store import EvidenceStore
from prism.providers import MockLLMProvider
from prism.providers.base import BaseLLMProvider
from prism.simulator.critic import (
    CritiqueCode,
    CritiqueFinding,
    TrajectoryCritique,
    TreeCritique,
)
from prism.tools.evidence_pool_search import EvidencePoolSearchTool
from prism.tools.mock_search import MockSearchTool
from prism.tools.web_search import WebSearchTool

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
        [t_grounded, t_uncited, t_missing_ref],
        evidence_store=store,
        verified_evidence_ids={"ev_valid"},
    )
    assert rate == pytest.approx(1.0 / 3.0, rel=1e-3)
    assert compute_evidence_grounding_rate([t_grounded], evidence_store=store) == 0.0
    assert compute_evidence_grounding_rate([t_grounded], verified_evidence_ids={"ev_valid"}) == 0.0
    synthetic_store = EvidenceStore(":memory:")
    synthetic_store.add_item(valid_ev.model_copy(update={"source_reference": "synthetic://review"}))
    assert (
        compute_evidence_grounding_rate(
            [t_grounded], evidence_store=synthetic_store, verified_evidence_ids={"ev_valid"}
        )
        == 0.0
    )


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

    rate = compute_evidence_grounding_rate(
        [t], evidence_store=store, critique=critique, verified_evidence_ids={"ev_1"}
    )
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


def test_aggregate_rates_are_pooled_by_scenario_count():
    diversity = compute_taxonomy_diversity([AssumptionCategory.USER_BEHAVIOR])
    one = create_system_scorecard("PRISM", 1.0, diversity, compute_compounding_depth([2]), 0.0)
    many = create_system_scorecard(
        "PRISM", 0.0, diversity, compute_compounding_depth([1] * 99), 1.0
    )
    aggregate = aggregate_comparative_scorecards(
        [
            compare_systems("p1", "One", one, one),
            compare_systems("p2", "Many", many, many),
        ]
    )
    assert aggregate.prism_scores.grounding_rate == pytest.approx(0.01)
    assert aggregate.prism_scores.hallucination_rate == pytest.approx(0.99)
    assert aggregate.prism_scores.average_compounding_depth == pytest.approx(1.01)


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
    assert load_verified_evidence_ids() == set()


def test_source_verification_requires_item_level_link(tmp_path: Path):
    path = tmp_path / "evidence.json"
    path.write_text(
        json.dumps(
            {
                "items": [
                    {"id": "unverified", "text": "A complaint", "source": "Review"},
                    {
                        "id": "verified",
                        "text": "Motor failed",
                        "source": "Review",
                        "source_url": "https://example.com/reviews/123",
                        "source_verified": True,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    items = load_curated_analog_evidence(path)
    assert len(items) == 2
    assert items[0].source_reference.startswith("synthetic://")
    assert load_verified_evidence_ids(path) == {"verified"}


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
    # Smoke fixtures use the same product statements and cannot claim empirical wins.
    assert scorecard.prism_scores.evaluation_mode == "fixture_smoke"
    assert scorecard.prism_scores.grounding_rate == 0.0
    assert scorecard.prism_scores.average_compounding_depth == 1.0
    assert scorecard.prism_scores.hallucination_rate == 1.0
    assert scorecard.baseline_scores.grounding_rate == 0.0
    assert scorecard.baseline_scores.average_compounding_depth == 1.0
    assert scorecard.baseline_scores.hallucination_rate == 1.0
    assert scorecard.grounding_rate_delta == 0.0
    assert scorecard.compounding_depth_delta == 0.0
    assert scorecard.hallucination_reduction == 0.0


def test_mock_benchmark_uses_unseen_product_statements():
    product = ProductIdea(
        id="prod_pet_feeder",
        name="Automatic Pet Feeder",
        one_liner="Feeds pets on schedule",
        description="A timed food dispenser with a mobile app.",
        features=(
            FeatureSpec(
                id="feed_timer",
                name="Feed Timer",
                description="Dispenses food on a schedule",
                critical_dependencies=("stable mains power",),
            ),
        ),
        target_personas=(
            Persona(
                id="pet_owner",
                name="Pet Owner",
                role_or_context="At work",
                behavioral_tendencies=("Often checks the bowl remotely",),
            ),
        ),
    )
    items = load_curated_analog_evidence()
    store = EvidenceStore(":memory:")
    store.add_items(items)
    scorecard = run_benchmark_product(product, MockLLMProvider(), store, MockSearchTool(items))
    trace = scorecard.prism_scores.trace
    statements = [risk["statement"] for risk in trace["risk_drafts"]]
    assert any("stable mains power" in statement for statement in statements)
    assert any("checks the bowl remotely" in statement for statement in statements)
    assert not any("backpack" in statement.lower() for statement in statements)
    assert scorecard.prism_scores.grounding_rate == 0.0


def test_cli_runs_multiple_unseen_product_profiles(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    products_path = tmp_path / "products.json"
    products_path.write_text(
        json.dumps(
            {
                "benchmark_products": [
                    {
                        "id": "pet_feeder",
                        "name": "Pet Feeder",
                        "one_liner": "Feeds pets",
                        "description": "Timed meal dispenser",
                        "features": [
                            {
                                "id": "motor",
                                "name": "Motor",
                                "description": "Dispenses food",
                                "critical_dependencies": ["stable power"],
                            }
                        ],
                    },
                    {
                        "id": "warehouse_scanner",
                        "name": "Warehouse Scanner",
                        "one_liner": "Counts stock",
                        "description": "Handheld inventory scanner",
                        "features": [
                            {
                                "id": "barcode",
                                "name": "Barcode Reader",
                                "description": "Reads labels",
                                "critical_dependencies": ["clean labels"],
                            }
                        ],
                    },
                    {
                        "id": "billing_reminder",
                        "name": "Billing Reminder",
                        "one_liner": "Reminds customers",
                        "description": "Sends payment reminders",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    result = main(
        [
            "--provider",
            "mock",
            "--products-path",
            str(products_path),
            "--output-dir",
            str(tmp_path / "out"),
            "--format",
            "json",
        ]
    )
    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["products_evaluated"]) == 3
    for card in payload["products_evaluated"]:
        statements = " ".join(risk["statement"] for risk in card["prism"]["trace"]["risk_drafts"])
        assert card["prism"]["grounding_rate"] == 0.0
        assert "backpack" not in statements.lower()
    assert (
        "stable power"
        in payload["products_evaluated"][0]["prism"]["trace"]["risk_drafts"][0]["statement"]
    )
    assert (
        "clean labels"
        in payload["products_evaluated"][1]["prism"]["trace"]["risk_drafts"][0]["statement"]
    )
    assert (
        "Sends payment reminders"
        in payload["products_evaluated"][2]["prism"]["trace"]["risk_drafts"][0]["statement"]
    )


def test_live_tracks_score_generated_steps_and_verified_citations():
    """A local provider exercises the live orchestration without making network calls."""
    product = ProductIdea(
        id="prod_feeder",
        name="Pet Feeder",
        one_liner="Feeds pets",
        description="Timed meals",
        features=(FeatureSpec(id="f1", name="Timer", description="Schedules meals"),),
    )
    evidence = EvidenceItem(
        id="review_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://example.com/reviews/1",
        title_or_context="Feeder review",
        content="The feeder motor jammed and missed a meal.",
        relevance_score=0.9,
    )
    unrelated = EvidenceItem(
        id="synthetic_bag",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="synthetic://benchmark/bag",
        title_or_context="Backpack",
        content="A backpack sensor failed.",
        relevance_score=0.9,
    )

    class LocalProvider(BaseLLMProvider):
        def __init__(self):
            self.prompts = []

        def generate_structured(self, prompt, response_model, **kwargs):
            self.prompts.append(prompt)
            if response_model is AssumptionExtractionBatch:
                return AssumptionExtractionBatch(
                    assumptions=[
                        RawAssumptionItem(
                            category=AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
                            statement="Feeder motor reliably dispenses each meal",
                        )
                    ]
                )
            if response_model is ReActDecision:
                return ReActDecision(
                    thought="Find motor reports", query="motor", is_conclusive=True
                )
            if response_model is RiskBatch:
                return RiskBatch(
                    risks=[
                        RiskDraft(
                            statement="Motor jam leads to missed meal",
                            category=AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
                            evidence_ids=["review_1"],
                            steps=[
                                RiskStepDraft(
                                    actor="Motor",
                                    event="Motor jams",
                                    consequence="Meal missed",
                                    impact="Pet waits",
                                ),
                                RiskStepDraft(
                                    actor="Owner",
                                    event="Owner notices late",
                                    consequence="Manual feeding needed",
                                    impact="Trust falls",
                                ),
                            ],
                        )
                    ]
                )
            raise AssertionError(response_model)

        def generate_text(self, prompt, **kwargs):
            raise AssertionError("Text generation should not be used")

        async def generate_structured_async(self, prompt, response_model, **kwargs):
            return self.generate_structured(prompt, response_model, **kwargs)

        async def generate_text_async(self, prompt, **kwargs):
            return self.generate_text(prompt, **kwargs)

    store = EvidenceStore(":memory:")
    store.add_item(evidence)
    store.add_item(unrelated)
    provider = LocalProvider()
    prism = run_prism_track(
        product, provider, store, MockSearchTool([evidence, unrelated]), {"review_1"}
    )
    baseline = run_baseline_track(product, provider, store, [evidence, unrelated], {"review_1"})
    assert prism.average_compounding_depth == 2
    assert baseline.average_compounding_depth == 2
    assert prism.grounding_rate == 0.0  # Uncited steps remain unverified.
    assert baseline.grounding_rate == 0.0  # Step support is unknown.
    assert prism.hallucination_rate == 1.0
    assert "UNSUPPORTED_CLAIM" in prism.trace["audited_report"]["executive_summary"]
    assert "UNSUPPORTED_CLAIM" in baseline.trace["audited_report"]["executive_summary"]
    assert "Motor jam leads to missed meal" in prism.trace["risk_drafts"][0]["statement"]
    assert all("backpack" not in prompt.lower() for prompt in provider.prompts)

    def web_response(request):
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(
                200,
                text='<a class="result__a" href="https://docs.example.org/feeder">Motor issue</a>',
            )
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text=(
                "<title>Feeder motor issue</title><p>The feeder motor jammed and missed a meal. "
                "The owner had to feed the pet manually and inspect the dispenser for obstructions.</p>"
            ),
        )

    web = WebSearchTool(
        client=httpx.Client(transport=httpx.MockTransport(web_response)),
        resolver=lambda host, port: "93.184.216.34",
    )
    provider = LocalProvider()
    live_card = run_benchmark_product(product, provider, store, web)
    json.dumps(live_card.to_dict())  # Real selected-passage traces must survive CLI JSON export.
    sources = live_card.prism_scores.trace["web_sources"]
    assert len(sources) == 1
    assert sources[0]["url"] == "https://docs.example.org/feeder"
    assert sources[0]["claim_support"] == "unassessed"
    assert sources[0]["url"] in provider.prompts[-1]  # Baseline receives the same fetched source.
    assert live_card.prism_scores.grounding_rate == 0.0

    pool_item = EvidenceItem(
        id="pool_feeder_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://example.com/feeder/analog",
        title_or_context="Automatic feeder motor review",
        content="The pet feeder motor jammed during a scheduled meal.",
        verified=False,
    )
    store.add_item(pool_item)
    pool = EvidencePoolSearchTool(store)
    provider = LocalProvider()
    combined = run_benchmark_product(product, provider, store, web, pool_tool=pool)
    trace = combined.prism_scores.trace
    assert trace["web_sources"]
    assert [item["id"] for item in trace["pool_sources"]] == ["pool_feeder_1"]
    assert trace["pool_queries"]
    assert any("pool_feeder_1" in prompt for prompt in provider.prompts)
    assert any("Source verified: False" in prompt for prompt in provider.prompts)


def test_run_benchmarks_end_to_end(tmp_path: Path):
    """Executes full benchmark suite across all reference products and verifies saved outputs."""
    scorecards, aggregate = run_benchmarks(
        products_path=None,
        provider_type="mock",
        output_dir=tmp_path,
        output_format="table",
    )

    assert len(scorecards) >= 2
    assert aggregate.prism_scores.grounding_rate == 0.0
    assert aggregate.baseline_scores.grounding_rate == 0.0

    # Verify saved files
    saved_json = list(tmp_path.glob("benchmark_scorecard_*.json"))
    saved_md = list(tmp_path.glob("benchmark_scorecard_*.md"))
    assert len(saved_json) == 1
    assert len(saved_md) == 1

    content = json.loads(saved_json[0].read_text(encoding="utf-8"))
    assert "aggregate" in content
    assert len(content["products_evaluated"]) >= 2


def test_run_evals_cli_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Verifies CLI argument parsing and execution with exit code 0."""
    exit_code = main(["--provider", "mock", "--output-dir", str(tmp_path), "--format", "json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["evaluation_mode"] == "fixture_smoke"
    assert len(payload["products_evaluated"]) == 2


def test_run_benchmark_product_with_max_ten_personas():
    """Verify that benchmark runner successfully processes a product with exactly 10 personas."""
    personas = [
        Persona(
            id=f"persona_{i}",
            name=f"User Role {i}",
            role_or_context=f"Operating role {i}",
            friction_tolerance=0.1 * (i + 1),
            behavioral_tendencies=(f"Habit {i}",),
        )
        for i in range(10)
    ]
    product = ProductIdea(
        id="prod_ten_personas",
        name="Enterprise Multi-Role Portal",
        one_liner="Portal for 10 distinct organizational roles.",
        description="Complex enterprise system with 10 distinct persona types.",
        features=(
            FeatureSpec(
                id="f1",
                name="Role Switcher",
                description="Switches context between organizational roles",
                critical_dependencies=("SSO directory sync",),
            ),
        ),
        target_personas=personas,
        operational_context="High security compliance environment.",
    )
    assert len(product.target_personas) == 10

    provider = MockLLMProvider()
    store = EvidenceStore(":memory:")
    search_tool = MockSearchTool([])
    scorecard = run_benchmark_product(product, provider, store, search_tool, set())

    assert scorecard.product_name == "Enterprise Multi-Role Portal"
    assert scorecard.prism_scores.total_trajectories_or_scenarios >= 1
    assert scorecard.baseline_scores.total_trajectories_or_scenarios >= 1
    # Check that PRISM trace has trajectories and assumptions reflecting multi-persona risks
    assert len(scorecard.prism_scores.trace["assumptions"]) >= 10


def test_source_links_formatting():
    prism_score = create_system_scorecard(
        system_name="PRISM Multi-Stage",
        grounding_rate=0.0,
        diversity=compute_taxonomy_diversity([]),
        depth=compute_compounding_depth([]),
        hallucination_rate=0.0,
        total_assumptions_or_risks=0,
        total_trajectories=0,
        evaluation_mode="live",
        trace={
            "web_sources": [
                {
                    "evidence_id": "web_12345",
                    "url": "https://example.com/item (v1)?q=test&a=1",
                }
            ]
        },
    )
    base_score = create_system_scorecard(
        system_name="Baseline LLM",
        grounding_rate=0.0,
        diversity=compute_taxonomy_diversity([]),
        depth=compute_compounding_depth([]),
        hallucination_rate=0.0,
        total_assumptions_or_risks=0,
        total_trajectories=0,
        evaluation_mode="live",
    )
    card = compare_systems("p1", "Product 1", prism_score, base_score)
    links = _source_links(card)
    assert "[web_12345](https://example.com/item%20%28v1%29?q=test&a=1)" in links


def test_run_evals_cli_rejects_mock_with_web_search(capsys: pytest.CaptureFixture[str]):
    exit_code = main(["--provider", "mock", "--web-search", "duckduckgo"])
    assert exit_code == 1
    assert "Live web search requires --provider navigator" in capsys.readouterr().err


def test_run_baseline_track_standalone_without_store():
    product = ProductIdea(
        id="p_test",
        name="Test",
        one_liner="Test one liner",
        description="Test description",
        features=(),
        target_personas=(),
    )
    item = EvidenceItem(
        id="item_1",
        source_type=EvidenceSourceType.WEB_SEARCH,
        source_reference="https://docs.example.org/item",
        title_or_context="Item 1",
        content="Evidence content text",
    )
    scorecard = run_baseline_track(
        product=product,
        provider=MockLLMProvider(),
        evidence_store=None,
        evidence_items=[item],
    )
    assert scorecard.system_name == "Baseline LLM (Zero-Shot)"
