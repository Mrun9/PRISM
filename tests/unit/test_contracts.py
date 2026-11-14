"""Unit tests for PRISM data contracts."""

import pytest
from pydantic import ValidationError

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.evidence import (
    EvidenceItem,
    EvidenceSourceType,
)
from prism.contracts.product import MAX_TARGET_PERSONAS, FeatureSpec, Persona, ProductIdea
from prism.contracts.report import (
    CitationAuditResult,
    ExperimentType,
    RiskToValidate,
    StressTestReport,
    ValidationExperiment,
)
from prism.contracts.scenario import FailureStep, FailureTrajectory, TerminalOutcome


def test_product_idea_contract():
    persona = Persona(
        id="p1",
        name="College Student",
        role_or_context="Dormitory resident",
        friction_tolerance=0.4,
        behavioral_tendencies=["Impatient during peak hours", "Values immediacy"],
    )
    feature = FeatureSpec(
        id="f1",
        name="Live Machine Status",
        description="Shows real-time washer/dryer availability",
        critical_dependencies=["Sensor hardware", "Dorm Wi-Fi connectivity"],
    )
    product = ProductIdea(
        id="prod_laundry_1",
        name="Campus Laundry App",
        one_liner="Track dorm washing machine availability in real-time.",
        description="An IoT mobile app helping college students reserve and check dorm laundry machines.",
        target_personas=[persona],
        features=[feature],
        operational_context="High peak demand on Sunday evenings; noisy Wi-Fi network.",
    )

    assert product.name == "Campus Laundry App"
    assert len(product.target_personas) == 1
    assert product.target_personas[0].friction_tolerance == 0.4
    assert len(product.features) == 1


def test_persona_validation_bounds():
    with pytest.raises(ValidationError):
        Persona(
            id="p_bad",
            name="Invalid Persona",
            role_or_context="Context",
            friction_tolerance=1.5,  # Exceeds max 1.0
        )


def test_assumption_contract():
    assumption = Assumption(
        id="asm_1",
        product_id="prod_laundry_1",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust that a machine listed as 'available' is truly empty.",
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["f1"],
    )

    assert assumption.category == AssumptionCategory.TRUST_AND_PERCEPTION
    assert assumption.criticality == AssumptionPriority.CRITICAL


def test_evidence_item_contract():
    evidence = EvidenceItem(
        id="ev_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://apps.apple.com/app/dorm-laundry/id123",
        title_or_context="LaundryView User Reviews",
        content="App always says washer is open, but when I walk downstairs someone's clothes are in it.",
        relevance_score=0.95,
    )

    assert evidence.source_type == EvidenceSourceType.APP_REVIEWS
    assert evidence.relevance_score == 0.95


def test_failure_trajectory_contract():
    step1 = FailureStep(
        step_number=1,
        event_description="App displays washer 3 as vacant.",
        actor="System",
        direct_consequence="Student decides to carry basket downstairs.",
        emotional_or_friction_impact="High confidence and anticipation.",
    )
    step2 = FailureStep(
        step_number=2,
        event_description="Student discovers washer 3 is actively running a cycle.",
        actor="Student",
        direct_consequence="Student cannot complete laundry and must haul clothes back.",
        emotional_or_friction_impact="Severe frustration and suspicion of app accuracy.",
    )

    trajectory = FailureTrajectory(
        id="traj_1",
        trigger_assumption_id="asm_1",
        title="Stale Availability Trust Cascade",
        steps=[step1, step2],
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.85,
        plausibility_score=0.9,
        supporting_evidence_ids=["ev_1"],
    )

    assert len(trajectory.steps) == 2
    assert trajectory.terminal_outcome == TerminalOutcome.TRUST_EROSION
    assert trajectory.severity == 0.85


def test_report_and_experiment_contract():
    assumption = Assumption(
        id="asm_1",
        product_id="prod_laundry_1",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust displayed washer status",
    )
    trajectory = FailureTrajectory(
        id="traj_1",
        trigger_assumption_id="asm_1",
        title="Stale status wastes trip",
        steps=(
            FailureStep(
                step_number=1,
                actor="Student",
                event_description="Student walks to laundry room",
                direct_consequence="Machine is in use",
                emotional_or_friction_impact="Frustration",
            ),
        ),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.7,
    )
    experiment = ValidationExperiment(
        id="exp_1",
        target_assumption_id="asm_1",
        title="One-Week Ground Truth Discrepancy Pilot",
        experiment_type=ExperimentType.PILOT_PROTOTYPE,
        setup_description="Manually audit physical machine state vs app state 3 times daily for 7 days.",
        duration_days=7,
        cost_estimate="Zero",
        success_threshold="App status matches physical machine >= 95% of observations.",
    )

    risk = RiskToValidate(
        id="risk_1",
        title="Availability Inaccuracy Latency",
        question_to_validate="How accurate must machine availability be for students to keep trusting the app?",
        associated_trajectory_id="traj_1",
        critical_metric="Mismatch rate between reported status and physical reality",
        recommended_experiment=experiment,
    )

    report = StressTestReport(
        product_id="prod_laundry_1",
        product_name="Campus Laundry App",
        executive_summary="Identified high vulnerability in real-time trust due to sensor latency.",
        assumptions_evaluated=[assumption],
        failure_trajectories=[trajectory],
        risks_to_validate=[risk],
        citation_audits=[CitationAuditResult(trajectory_id="traj_1", citation_supported=True)],
        grounding_rate=1.0,
    )

    assert report.product_name == "Campus Laundry App"
    assert len(report.risks_to_validate) == 1
    assert report.risks_to_validate[0].recommended_experiment is not None
    assert report.grounding_rate == 1.0


def test_product_idea_max_personas_boundary():
    """Verify that ProductIdea accepts up to MAX_TARGET_PERSONAS (10) and rejects > 10."""
    assert MAX_TARGET_PERSONAS == 10

    personas_10 = [
        Persona(
            id=f"p_{i}",
            name=f"Persona {i}",
            role_or_context=f"Context {i}",
            friction_tolerance=0.5,
        )
        for i in range(10)
    ]

    product = ProductIdea(
        id="prod_multi_persona",
        name="Multi-Persona App",
        one_liner="App for diverse user groups.",
        description="A multi-persona platform supporting up to 10 distinct user profiles.",
        target_personas=personas_10,
    )
    assert len(product.target_personas) == 10

    # 11th persona should violate max_length constraint
    personas_11 = personas_10 + [
        Persona(
            id="p_11",
            name="Persona 11",
            role_or_context="Extra persona",
            friction_tolerance=0.5,
        )
    ]
    with pytest.raises(ValidationError) as exc_info:
        ProductIdea(
            id="prod_too_many_personas",
            name="Overloaded App",
            one_liner="App with too many personas.",
            description="Exceeds maximum allowed personas.",
            target_personas=personas_11,
        )
    assert "target_personas" in str(exc_info.value)
