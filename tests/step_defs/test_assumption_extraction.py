"""BDD / Cucumber step definitions for Assumption Extraction & Anti-Hallucination."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from prism.assumption_engine import (
    AssumptionExtractionBatch,
    AssumptionExtractor,
    RawAssumptionItem,
)
from prism.contracts.assumption import AssumptionCategory, AssumptionPriority
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.providers.mock import MockLLMProvider

scenarios("../features/assumption_extraction.feature")


@pytest.fixture
def bdd_context():
    return {}


@given(parsers.parse('a product concept "{product_name}" with target persona "{persona_name}"'))
def init_product(bdd_context, product_name: str, persona_name: str):
    persona = Persona(
        id="p_student",
        name=persona_name,
        role_or_context="Undergraduate living in an 8-story dorm with shared laundry",
        friction_tolerance=0.35,
        behavioral_tendencies=["Carries heavy basket", "Hates wasted trips"],
    )
    feature = FeatureSpec(
        id="feat_live_status",
        name="Live Status Display",
        description="Shows real-time washer/dryer vacancy",
        critical_dependencies=["Basement Wi-Fi", "Vibration sensor pucks"],
    )
    product = ProductIdea(
        id="prod_laundry",
        name=product_name,
        one_liner="Check dorm washer and dryer vacancy from your phone.",
        description="Mobile app tracking dorm laundry machines.",
        target_personas=[persona],
        features=[feature],
        operational_context="Spotty basement Wi-Fi; peak Sunday hours.",
    )
    bdd_context["product"] = product
    bdd_context["persona"] = persona


@given(parsers.parse("the student has a friction tolerance threshold of {tolerance:f}"))
def set_student_tolerance(bdd_context, tolerance: float):
    bdd_context["persona"] = bdd_context["persona"].model_copy(
        update={"friction_tolerance": tolerance}
    )
    bdd_context["product"] = bdd_context["product"].model_copy(
        update={"target_personas": (bdd_context["persona"],)}
    )


@given("the student carries a heavy laundry basket down multiple flights of stairs")
def add_physical_habit(bdd_context):
    updated_tendencies = (
        *bdd_context["persona"].behavioral_tendencies,
        "Carries heavy basket down multiple flights of stairs",
    )
    bdd_context["persona"] = bdd_context["persona"].model_copy(
        update={"behavioral_tendencies": updated_tendencies}
    )
    bdd_context["product"] = bdd_context["product"].model_copy(
        update={"target_personas": (bdd_context["persona"],)}
    )


@when("the assumption engine extracts latent failure points")
def extract_assumptions_for_student(bdd_context):
    mock_provider = MockLLMProvider()
    raw_items = [
        RawAssumptionItem(
            category=AssumptionCategory.TRUST_AND_PERCEPTION,
            statement="Students trust that a machine shown as vacant in the app is actually empty.",
            criticality=AssumptionPriority.CRITICAL,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Students walk downstairs immediately upon seeing a vacant badge.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.USABILITY_AND_ACCESSIBILITY,
            statement="Students can view notification while carrying basket.",
            criticality=AssumptionPriority.MEDIUM,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
            statement="Basement sensor gateway delivers packets within 5 seconds.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
    ]
    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=raw_items))

    extractor = AssumptionExtractor(provider=mock_provider, min_assumptions=4)
    bdd_context["extracted"] = extractor.extract(bdd_context["product"])


@then(parsers.parse('the engine should identify assumption "{statement}"'))
def verify_statement(bdd_context, statement: str):
    matches = [a for a in bdd_context["extracted"] if statement in a.statement]
    assert len(matches) >= 1
    bdd_context["target_assumption"] = matches[0]


@then(parsers.parse('the assumption category should be "{category}"'))
def verify_category(bdd_context, category: str):
    assert bdd_context["target_assumption"].category.value == category


@then(parsers.parse('the criticality should be "{criticality}"'))
def verify_criticality(bdd_context, criticality: str):
    assert bdd_context["target_assumption"].criticality.value == criticality


@given("a product concept with only 2 genuine human friction points")
def simple_product_concept(bdd_context):
    product = ProductIdea(
        id="prod_simple",
        name="Minimal Keychain Tracker",
        one_liner="Beeps when you press a button on your phone.",
        description="Bluetooth buzzer tag.",
    )
    bdd_context["product"] = product
    bdd_context["provider"] = MockLLMProvider()

    # Pass 1 provides only 2 genuine assumptions
    pass_1 = [
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Users remember to replace the coin battery once a year.",
            criticality=AssumptionPriority.HIGH,
        ),
        RawAssumptionItem(
            category=AssumptionCategory.TRUST_AND_PERCEPTION,
            statement="Users trust the buzzer is loud enough to hear under a couch cushion.",
            criticality=AssumptionPriority.CRITICAL,
        ),
    ]
    # Pass 2 genuinely finds no missing gaps (empty list)
    bdd_context["provider"].queue_structured(AssumptionExtractionBatch(assumptions=pass_1))
    bdd_context["provider"].queue_structured(AssumptionExtractionBatch(assumptions=[]))


@when("the assumption engine evaluates the concept")
def evaluate_simple_concept(bdd_context):
    extractor = AssumptionExtractor(provider=bdd_context["provider"], min_assumptions=4)
    bdd_context["extracted"] = extractor.extract(bdd_context["product"])


@then(parsers.parse("it should preserve honest scarcity and return only {count:d} assumptions"))
def verify_scarcity(bdd_context, count: int):
    assert len(bdd_context["extracted"]) == count


@then("it should not hallucinate trivial filler assumptions")
def verify_no_hallucinations(bdd_context):
    for a in bdd_context["extracted"]:
        assert len(a.statement) > 10
        assert a.criticality in (AssumptionPriority.CRITICAL, AssumptionPriority.HIGH)
