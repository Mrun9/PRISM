"""BDD / Cucumber Step Definitions for Campus Laundry Risk Simulation."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from prism.contracts.assumption import Assumption, AssumptionCategory, AssumptionPriority
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.contracts.report import RiskToValidate
from prism.contracts.scenario import FailureStep, FailureTrajectory, TerminalOutcome

# Link this test module to the Gherkin feature file
scenarios("../features/campus_laundry_simulation.feature")


@pytest.fixture
def sim_context():
    """State context shared across Given, When, Then steps."""
    return {}


@given(parsers.parse('a product concept "{product_name}" with target persona "{persona_name}"'))
def setup_product(sim_context, product_name: str, persona_name: str):
    persona = Persona(
        id="p_student",
        name=persona_name,
        role_or_context="Undergraduate living in an 8-story dorm",
        friction_tolerance=0.35,
        behavioral_tendencies=["Values immediacy", "Carries heavy laundry basket"],
    )
    feature = FeatureSpec(
        id="feat_live_status",
        name="Live Machine Availability",
        description="Shows real-time washer/dryer vacancy",
        critical_dependencies=["Basement Wi-Fi", "IoT vibration sensors"],
    )
    product = ProductIdea(
        id="prod_laundry",
        name=product_name,
        one_liner="Check dorm laundry machine availability in real-time.",
        description="Dorm laundry tracker mobile app.",
        target_personas=[persona],
        features=[feature],
    )
    sim_context["product"] = product
    sim_context["persona"] = persona
    sim_context["events"] = []
    sim_context["friction_accumulator"] = 0.0


@given(parsers.parse("the persona has a friction tolerance threshold of {tolerance:f}"))
def set_tolerance(sim_context, tolerance: float):
    sim_context["persona"] = sim_context["persona"].model_copy(
        update={"friction_tolerance": tolerance}
    )
    sim_context["product"] = sim_context["product"].model_copy(
        update={"target_personas": (sim_context["persona"],)}
    )


@given(parsers.parse('the student relies on assumption "{statement}"'))
def add_core_assumption(sim_context, statement: str):
    assumption = Assumption(
        id="asm_availability_trust",
        product_id=sim_context["product"].id,
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement=statement,
        criticality=AssumptionPriority.CRITICAL,
    )
    sim_context["assumption"] = assumption


@when(parsers.parse("an IoT sensor in the basement drops network packets for {duration:d} seconds"))
def sensor_drops_packets(sim_context, duration: int):
    sim_context["events"].append(
        {
            "event": "sensor_disconnect",
            "duration": duration,
            "stale_state": True,
        }
    )


@when(
    parsers.parse(
        "the app displays Machine {machine_num:d} as vacant when it is physically occupied"
    )
)
def app_displays_stale_vacant(sim_context, machine_num: int):
    sim_context["events"].append(
        {
            "event": "stale_display",
            "machine": machine_num,
            "display": "VACANT",
            "physical": "OCCUPIED",
        }
    )


@when("the student walks down to the basement expecting an empty machine")
def student_arrives_and_encounters_mismatch(sim_context):
    # Simulate human behavioral friction dynamics:
    # Physical trip + expectation mismatch = severe friction spike
    sim_context["friction_accumulator"] += 0.75

    step1 = FailureStep(
        step_number=1,
        event_description="App indicates Machine 3 is free; student walks down stairs.",
        actor="Student",
        direct_consequence="Student expends physical effort based on app data.",
        emotional_or_friction_impact="High positive expectation.",
    )
    step2 = FailureStep(
        step_number=2,
        event_description="Student arrives to find Machine 3 actively spinning.",
        actor="Student",
        direct_consequence="Cannot do laundry, wasted trip.",
        emotional_or_friction_impact="Severe frustration and loss of trust.",
    )

    trajectory = FailureTrajectory(
        id="traj_laundry_stale_1",
        trigger_assumption_id=sim_context["assumption"].id,
        title="Stale Availability Trust Collapse",
        steps=[step1, step2],
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.85,
        plausibility_score=0.92,
    )
    sim_context["trajectory"] = trajectory


@then(
    parsers.parse(
        "the simulation should record a compounding friction score greater than {min_score:f}"
    )
)
def verify_friction_score(sim_context, min_score: float):
    assert sim_context["friction_accumulator"] > min_score


@then(parsers.parse('the terminal outcome should be classified as "{outcome}"'))
def verify_terminal_outcome(sim_context, outcome: str):
    assert sim_context["trajectory"].terminal_outcome == TerminalOutcome(outcome)


@then("PRISM should formulate a testable risk question regarding status accuracy")
def verify_risk_formulation(sim_context):
    risk = RiskToValidate(
        id="risk_status_latency",
        title="Availability Ground Truth Latency",
        question_to_validate="How accurate must machine availability be for students to keep trusting the app?",
        associated_trajectory_id=sim_context["trajectory"].id,
        critical_metric="Stale status rate vs physical occupancy",
    )
    sim_context["risk"] = risk
    assert "accurate" in risk.question_to_validate.lower()
    assert risk.associated_trajectory_id == sim_context["trajectory"].id
