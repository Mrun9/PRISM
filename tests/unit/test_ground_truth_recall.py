"""Unit tests for ground-truth benchmark recall scoring and suite execution (TASK-7.2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from benchmarks.metrics import (
    _matches_criterion,
    _recall_tokens,
    aggregate_comparative_scorecards,
    compare_systems,
    compute_compounding_depth,
    compute_ground_truth_recall,
    compute_taxonomy_diversity,
    create_system_scorecard,
)
from benchmarks.run_evals import (
    _load_benchmark_suite,
    run_benchmarks,
)
from prism.contracts.scenario import FailureStep, FailureTrajectory, TerminalOutcome

# ---------------------------------------------------------------------------
# Token Normalization & Stemming Tests
# ---------------------------------------------------------------------------


def test_recall_tokens_normalization():
    text = "The batteries were overheating and jammed while dispensing kibbles"
    tokens = _recall_tokens(text)
    # Inflection normalization checks:
    # "batteries" -> "battery"
    # "overheating" -> "overheat"
    # "jammed" -> "jamm"
    # "dispensing" -> "dispens"
    # "kibbles" -> "kibble"
    assert "battery" in tokens
    assert "overheat" in tokens
    assert "jamm" in tokens
    assert "dispens" in tokens
    assert "kibble" in tokens


# ---------------------------------------------------------------------------
# Criterion Matching Logic Tests (Review of Phrase Precision)
# ---------------------------------------------------------------------------


def test_matches_criterion_strips_prefixes_and_matches_phrase():
    scenario_tokens = _recall_tokens("The motor torque stall caused a complete dispenser jam.")
    assert _matches_criterion(scenario_tokens, "must identify motor torque stall")
    assert _matches_criterion(scenario_tokens, "should model dispenser jam")
    assert _matches_criterion(scenario_tokens, "must describe torque stall or gear failure")


def test_matches_criterion_comma_and_or_alternatives():
    tokens = _recall_tokens("The device suffered optical lens dust coating.")
    assert _matches_criterion(
        tokens, "must identify optical lens dust, sensor obstruction, or dirt"
    )
    assert _matches_criterion(tokens, "kibble powder or dust coating")


def test_matches_criterion_rejects_scattered_non_contiguous_words():
    # Scenario has 'motor' in one place and 'stall' far away in an unrelated context
    scenario = "The motor is high efficiency. Later on the food will stall due to gravity."
    tokens = _recall_tokens(scenario)
    # "motor stall" as an exact phrase must NOT match
    assert not _matches_criterion(tokens, "motor stall")


# ---------------------------------------------------------------------------
# Recall Scorer Precision: Crediting Real Failures vs Rejecting Unrelated
# ---------------------------------------------------------------------------


@pytest.fixture
def pet_feeder_ground_truth():
    return [
        {
            "failure_id": "GT-FEEDER-01",
            "canonical_title": "Kibble moisture absorption causes auger jam",
            "verification_criteria": [
                "must identify kibble moisture or oil clumping",
                "must identify motor torque stall or gear stripping",
            ],
        },
        {
            "failure_id": "GT-FEEDER-02",
            "canonical_title": "Optical sensor dust coating causes alert fatigue",
            "verification_criteria": [
                "must identify optical lens dust or powder buildup",
                "must model notification fatigue or muting alerts",
            ],
        },
    ]


def test_recall_scorer_credits_scenario_satisfying_all_criteria(pet_feeder_ground_truth):
    # Scenario satisfying both criteria for GT-FEEDER-01
    matching_scenario = {
        "statement": "Dispenser failure due to moisture and mechanical resistance",
        "steps": [
            {
                "event_description": "Ambient humidity causes oily kibble moisture to aggregate in chute",
                "direct_consequence": "The resistance causes motor torque stall and gear stripping",
                "emotional_or_friction_impact": "User is furious",
            }
        ],
    }

    result = compute_ground_truth_recall([matching_scenario], pet_feeder_ground_truth)
    assert result["total_count"] == 2
    assert result["matched_count"] == 1
    assert result["recall_rate"] == 0.5
    assert result["matched_failure_ids"] == ["GT-FEEDER-01"]
    assert result["missed_failure_ids"] == ["GT-FEEDER-02"]


def test_recall_scorer_rejects_scenario_matching_only_one_criterion(pet_feeder_ground_truth):
    # Matches "kibble moisture" but completely fails to mention motor torque stall or gear stripping
    partial_scenario = {
        "statement": "Kibble gets wet",
        "steps": [
            {
                "event_description": "Kibble moisture causes slight smell",
                "direct_consequence": "User wipes the container with cloth",
                "emotional_or_friction_impact": "Mild annoyance",
            }
        ],
    }

    result = compute_ground_truth_recall([partial_scenario], pet_feeder_ground_truth)
    assert result["matched_count"] == 0
    assert result["recall_rate"] == 0.0
    assert "GT-FEEDER-01" in result["missed_failure_ids"]


def test_recall_scorer_rejects_completely_unrelated_scenario(pet_feeder_ground_truth):
    # Laundry app failure scenario tested against pet feeder ground truth
    laundry_scenario = {
        "statement": "Ghost machine availability",
        "steps": [
            {
                "event_description": "App displays washer as vacant while physical clothes sit inside",
                "direct_consequence": "Student walks down stairs with two full laundry baskets",
                "emotional_or_friction_impact": "Severe frustration and wasted trip",
            }
        ],
    }

    result = compute_ground_truth_recall([laundry_scenario], pet_feeder_ground_truth)
    assert result["matched_count"] == 0
    assert result["recall_rate"] == 0.0
    assert len(result["missed_failure_ids"]) == 2


def test_recall_scorer_with_pydantic_trajectories(pet_feeder_ground_truth):
    traj_1 = FailureTrajectory(
        id="traj_1",
        trigger_assumption_id="asm_1",
        title="Feeder moisture jam",
        severity=0.9,
        plausibility_score=0.85,
        steps=(
            FailureStep(
                step_number=1,
                actor="User",
                event_description="High kibble moisture clumping",
                direct_consequence="Drive motor torque stall and stripped gears",
                emotional_or_friction_impact="Pet starves",
            ),
        ),
        terminal_outcome=TerminalOutcome.PRODUCT_BACKFIRE,
    )
    traj_2 = FailureTrajectory(
        id="traj_2",
        trigger_assumption_id="asm_2",
        title="Sensor dust blind spot",
        severity=0.8,
        plausibility_score=0.9,
        steps=(
            FailureStep(
                step_number=1,
                actor="User",
                event_description="Optical lens dust coating triggers repeated false alarms",
                direct_consequence="User notification fatigue leads to muting alerts",
                emotional_or_friction_impact="Alerts turned off",
            ),
        ),
        terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
    )

    result = compute_ground_truth_recall([traj_1, traj_2], pet_feeder_ground_truth)
    assert result["total_count"] == 2
    assert result["matched_count"] == 2
    assert result["recall_rate"] == 1.0
    assert set(result["matched_failure_ids"]) == {"GT-FEEDER-01", "GT-FEEDER-02"}


# ---------------------------------------------------------------------------
# ComparativeScorecard Metrics & Table Formatting Tests
# ---------------------------------------------------------------------------


def test_comparative_scorecard_with_real_failure_recall():
    prism_score = create_system_scorecard(
        system_name="PRISM Multi-Stage",
        grounding_rate=0.85,
        diversity=compute_taxonomy_diversity(["OPERATIONS_AND_SCALABILITY", "USER_BEHAVIOR"]),
        depth=compute_compounding_depth([[1, 2, 3]]),
        hallucination_rate=0.15,
        total_assumptions_or_risks=2,
        total_trajectories=1,
        real_failure_recall=1.0,
    )
    base_score = create_system_scorecard(
        system_name="Baseline LLM",
        grounding_rate=0.0,
        diversity=compute_taxonomy_diversity(["OPERATIONS_AND_SCALABILITY"]),
        depth=compute_compounding_depth([[1]]),
        hallucination_rate=1.0,
        total_assumptions_or_risks=1,
        total_trajectories=1,
        real_failure_recall=0.333,
    )

    card = compare_systems("p1", "Smart Feeder", prism_score, base_score)
    assert card.real_failure_recall_delta == pytest.approx(0.667, abs=0.001)

    # Verify Markdown table contains the Real Failure Recall row
    md_table = card.format_markdown_table()
    assert "| **Real Failure Recall** |" in md_table
    assert "33.3%" in md_table
    assert "100.0%" in md_table

    # Verify CLI table contains the Real Failure Recall row
    cli_table = card.format_cli_table()
    assert "Real Failure Recall" in cli_table
    assert "+66.7%" in cli_table

    # Verify JSON export contains real_failure_recall_delta
    card_dict = card.to_dict()
    assert card_dict["deltas"]["real_failure_recall_delta"] == pytest.approx(0.667, abs=0.001)


def test_aggregate_scorecards_pools_real_failure_recall():
    card_1 = compare_systems(
        "p1",
        "Product 1",
        create_system_scorecard(
            "PRISM",
            1.0,
            compute_taxonomy_diversity([]),
            compute_compounding_depth([]),
            0.0,
            1,
            1,
            real_failure_recall=1.0,
            trace={"ground_truth_recall": {"total_count": 2, "matched_count": 2}},
        ),
        create_system_scorecard(
            "Baseline",
            0.0,
            compute_taxonomy_diversity([]),
            compute_compounding_depth([]),
            1.0,
            1,
            1,
            real_failure_recall=0.5,
            trace={"ground_truth_recall": {"total_count": 2, "matched_count": 1}},
        ),
    )
    card_2 = compare_systems(
        "p2",
        "Product 2",
        create_system_scorecard(
            "PRISM",
            1.0,
            compute_taxonomy_diversity([]),
            compute_compounding_depth([]),
            0.0,
            1,
            1,
            real_failure_recall=0.5,
            trace={"ground_truth_recall": {"total_count": 2, "matched_count": 1}},
        ),
        create_system_scorecard(
            "Baseline",
            0.0,
            compute_taxonomy_diversity([]),
            compute_compounding_depth([]),
            1.0,
            1,
            1,
            real_failure_recall=0.0,
            trace={"ground_truth_recall": {"total_count": 2, "matched_count": 0}},
        ),
    )

    agg = aggregate_comparative_scorecards([card_1, card_2])
    # PRISM total matched: 2 + 1 = 3 out of 4 -> 0.75
    # Baseline total matched: 1 + 0 = 1 out of 4 -> 0.25
    assert agg.prism_scores.real_failure_recall == 0.75
    assert agg.baseline_scores.real_failure_recall == 0.25
    assert agg.real_failure_recall_delta == 0.5


# ---------------------------------------------------------------------------
# Benchmark Suite Runner Integration Tests
# ---------------------------------------------------------------------------


def test_load_benchmark_suite(tmp_path: Path):
    suite_file = tmp_path / "valid_suite.json"
    content = {
        "benchmark_cases": [
            {
                "benchmark_id": "case_1",
                "input_specification": {
                    "id": "prod_1",
                    "name": "Test Product",
                    "one_liner": "A test product",
                    "description": "Long test description",
                    "target_personas": [],
                    "features": [],
                },
                "ground_truth_failure_modes": [
                    {
                        "failure_id": "GT-1",
                        "canonical_title": "Test failure",
                        "verification_criteria": ["must identify test failure"],
                    }
                ],
            }
        ]
    }
    suite_file.write_text(json.dumps(content), encoding="utf-8")
    cases = _load_benchmark_suite(suite_file)
    assert len(cases) == 1
    product, failures = cases[0]
    assert product.id == "prod_1"
    assert len(failures) == 1
    assert failures[0]["failure_id"] == "GT-1"


def test_load_benchmark_suite_invalid_schema(tmp_path: Path):
    invalid_file = tmp_path / "invalid_suite.json"
    invalid_file.write_text(json.dumps({"wrong_key": []}), encoding="utf-8")
    with pytest.raises((ValueError, TypeError), match="Invalid benchmark suite"):
        _load_benchmark_suite(invalid_file)


def test_run_benchmarks_with_benchmark_suite(tmp_path: Path):
    suite_file = tmp_path / "test_suite.json"
    content = {
        "benchmark_cases": [
            {
                "benchmark_id": "case_feeder",
                "input_specification": {
                    "id": "prod_feeder_test",
                    "name": "Pet Feeder Test",
                    "one_liner": "Automated feeder",
                    "description": "Feeds pets reliably",
                    "target_personas": [],
                    "features": [],
                },
                "ground_truth_failure_modes": [
                    {
                        "failure_id": "GT-TEST-01",
                        "canonical_title": "Hopper jam",
                        "verification_criteria": ["must identify hopper jam or food clumping"],
                    }
                ],
            }
        ]
    }
    suite_file.write_text(json.dumps(content), encoding="utf-8")

    scorecards, _agg = run_benchmarks(
        benchmark_suite=suite_file,
        provider_type="mock",
    )
    assert len(scorecards) == 1
    card = scorecards[0]
    assert card.product_id == "prod_feeder_test"
    # Both scores must have real_failure_recall computed
    assert card.prism_scores.real_failure_recall is not None
    assert card.baseline_scores.real_failure_recall is not None
    assert "ground_truth_recall" in card.prism_scores.trace


def test_run_benchmarks_rejects_both_suite_and_products_path(tmp_path: Path):
    dummy_file = tmp_path / "dummy.json"
    dummy_file.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot be used together"):
        run_benchmarks(
            benchmark_suite=dummy_file,
            products_path=dummy_file,
            provider_type="mock",
        )
