"""Unit tests for assumption deduplication and semantic similarity."""

from __future__ import annotations

from prism.assumption_engine.dedup import (
    are_assumptions_redundant,
    calculate_jaccard_similarity,
    deduplicate_assumptions,
)
from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)


def test_jaccard_similarity_calculation():
    text1 = "Students will not tolerate walking down stairs for an occupied machine"
    text2 = "Walking down stairs only to find an occupied machine causes students to abandon"
    sim = calculate_jaccard_similarity(text1, text2)
    assert sim > 0.40

    disjoint1 = "Battery life lasts three days"
    disjoint2 = "Students prefer credit card payments"
    assert calculate_jaccard_similarity(disjoint1, disjoint2) == 0.0


def test_are_assumptions_redundant():
    a1 = Assumption(
        id="asm_1",
        product_id="prod_laundry",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Users walk down stairs expecting empty machines.",
        criticality=AssumptionPriority.HIGH,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_live_status"],
    )
    a2 = Assumption(
        id="asm_2",
        product_id="prod_laundry",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Users walk down stairs expecting vacant machines.",
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_live_status"],
    )
    assert are_assumptions_redundant(a1, a2)


def test_deduplicate_assumptions_merges_priority_and_features():
    a1 = Assumption(
        id="asm_1",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust that a machine shown as vacant is actually empty.",
        criticality=AssumptionPriority.MEDIUM,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_live_status"],
    )
    a2 = Assumption(
        id="asm_2",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students completely trust that a machine shown as vacant in the app is actually empty.",
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_sensors"],
    )
    a3 = Assumption(
        id="asm_3",
        product_id="prod_laundry",
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Basement Wi-Fi maintains 99% uptime.",
        criticality=AssumptionPriority.HIGH,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_wifi"],
    )

    deduped = deduplicate_assumptions([a1, a2, a3])
    assert len(deduped) == 2

    # The merged assumption should adopt the higher priority CRITICAL
    merged_trust = next(a for a in deduped if a.category == AssumptionCategory.TRUST_AND_PERCEPTION)
    assert merged_trust.criticality == AssumptionPriority.CRITICAL
    assert "feat_live_status" in merged_trust.related_features
    assert "feat_sensors" in merged_trust.related_features


def test_deduplicate_assumptions_prevents_transitive_collapse():
    # A, B have 0.67 similarity; B, C have 0.67 similarity; A, C have 0.43 similarity
    a1 = Assumption(
        id="asm_t1",
        product_id="prod_laundry",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Dorm resident washes heavy blanket daily.",
        criticality=AssumptionPriority.HIGH,
    )
    a2 = Assumption(
        id="asm_t2",
        product_id="prod_laundry",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Dorm resident washes heavy towel daily.",
        criticality=AssumptionPriority.MEDIUM,
    )
    a3 = Assumption(
        id="asm_t3",
        product_id="prod_laundry",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Dorm resident cleans heavy towel daily.",
        criticality=AssumptionPriority.LOW,
    )

    # Verify pairwise Jaccard similarities
    sim_12 = calculate_jaccard_similarity(a1.statement, a2.statement)
    sim_23 = calculate_jaccard_similarity(a2.statement, a3.statement)
    sim_13 = calculate_jaccard_similarity(a1.statement, a3.statement)
    assert sim_12 >= 0.55
    assert sim_23 >= 0.55
    assert sim_13 < 0.55

    # Transitive collapse must NOT occur: A1 and A3 must not collapse into 1 cluster
    deduped = deduplicate_assumptions([a1, a2, a3], similarity_threshold=0.55)
    assert len(deduped) == 2


def test_deduplicate_assumptions_preserves_contradictory_status():
    a1 = Assumption(
        id="asm_uninvestigated_high",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust that a machine shown as vacant in the app is actually empty.",
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.UNINVESTIGATED,
    )
    a2 = Assumption(
        id="asm_contradictory_medium",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students completely trust that a machine shown as vacant in the app is empty.",
        criticality=AssumptionPriority.MEDIUM,
        status=ValidationStatus.CONTRADICTORY,
        confidence_score=0.75,
    )

    deduped = deduplicate_assumptions([a1, a2])
    assert len(deduped) == 1
    merged = deduped[0]
    # Priority escalates to CRITICAL, while status retains the empirical CONTRADICTORY finding
    assert merged.criticality == AssumptionPriority.CRITICAL
    assert merged.status == ValidationStatus.CONTRADICTORY
    assert merged.confidence_score == 0.75


def test_deduplicate_assumptions_resolves_conflicting_empirical_statuses():
    a1 = Assumption(
        id="asm_vuln",
        product_id="prod_laundry",
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Basement sensor puck battery reliably lasts six months.",
        criticality=AssumptionPriority.HIGH,
        status=ValidationStatus.VULNERABLE,
    )
    a2 = Assumption(
        id="asm_feas",
        product_id="prod_laundry",
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Basement sensor puck battery lasts six months reliably.",
        criticality=AssumptionPriority.MEDIUM,
        status=ValidationStatus.GROUNDED,
    )

    deduped = deduplicate_assumptions([a1, a2])
    assert len(deduped) == 1
    merged = deduped[0]
    # Conflicting empirical evidence (one vulnerable, one grounded) merges to CONTRADICTORY
    assert merged.status == ValidationStatus.CONTRADICTORY
